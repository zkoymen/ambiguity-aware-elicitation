"""The ambiguity-aware interview agent.

One interview turn:

1. analyze  - the model turns the stakeholder's reply into proposed ledger changes
              (new or revised requirements, resolved and new issues, covered areas);
2. apply    - the ledger validates and applies them; deterministic checks add
              vagueness issues the model missed;
3. select   - the selector ranks open issues and uncovered areas by value minus
              asking burden and either picks the next targets or decides to stop;
4. ask      - the model phrases one message about the chosen targets, or
5. document - when the selector stops, the model writes the final requirements
              document from the ledger and the conversation.

The model is called through `LLM`, a function from chat messages to text, so the
agent itself has no knowledge of providers, caching or the benchmark.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from . import prompts
from .detector import flag_vague_entries
from .ledger import Ledger
from .schemas import Analysis, Plan, PlannedArea, Questions
from .selector import Candidate, Policy, candidates, select

LLM = Callable[[list[dict[str, str]], bool], str]
Trace = Callable[[dict[str, Any]], None]
T = TypeVar("T", bound=BaseModel)

FALLBACK_AREAS = [
    PlannedArea(name="main user workflow", importance=3),
    PlannedArea(name="information shown on each page", importance=3),
    PlannedArea(name="inputs, rules and validation", importance=2),
    PlannedArea(name="error and empty states", importance=2),
    PlannedArea(name="navigation and page structure", importance=2),
    PlannedArea(name="visual style", importance=1),
]

RECENT_EXCHANGES = 4  # follow-up questions rarely need more context than this


@dataclass
class Turn:
    role: str  # "agent" or "stakeholder"
    text: str


@dataclass
class ElicitationAgent:
    llm: LLM
    policy: Policy = field(default_factory=Policy)
    trace: Trace | None = None
    ledger: Ledger = field(default_factory=Ledger)
    history: list[Turn] = field(default_factory=list)
    questions_sent: int = 0
    finished: bool = False
    last_targets: list[str] = field(default_factory=list)

    # -- conversation entry points ---------------------------------------------

    def start(self, intent: str) -> str | None:
        """First message for a new interview; None means write the document now."""
        plan = self._structured(prompts.render("plan", intent=intent), Plan)
        if plan is None:
            plan = Plan(areas=FALLBACK_AREAS)
        self.ledger = Ledger.from_plan(intent, plan)
        self._emit("plan", areas=[a.name for a in self.ledger.areas])
        return self._next_message()

    def reply(self, answer: str) -> str | None:
        """React to a stakeholder answer; None means write the document now."""
        self._absorb(answer)
        return self._next_message()

    def document(self, final_answer: str | None = None) -> str:
        if final_answer is not None:
            self._absorb(final_answer)
        messages = prompts.render(
            "document",
            intent=self.ledger.intent,
            ledger=json.dumps(self.ledger.to_prompt(), ensure_ascii=False, indent=1),
            conversation=self._transcript(),
        )
        text = self.llm(messages, False).strip()
        if text.startswith("```"):
            text = text.strip("`").removeprefix("markdown").strip()
        if not text.startswith("#"):
            text = "# Requirements\n\n" + text
        self.finished = True
        self._emit("document", characters=len(text))
        return text

    # -- internals ---------------------------------------------------------------

    def _absorb(self, answer: str) -> None:
        self.history.append(Turn("stakeholder", answer))
        question = next((t.text for t in reversed(self.history[:-1]) if t.role == "agent"), "")
        messages = prompts.render(
            "analyze",
            intent=self.ledger.intent,
            ledger=json.dumps(self.ledger.to_prompt(), ensure_ascii=False, indent=1),
            question=question,
            answer=answer,
        )
        analysis = self._structured(messages, Analysis) or Analysis()
        self.ledger.apply(analysis)
        closed = self.ledger.close_unproductive(self.last_targets)
        flagged = flag_vague_entries(self.ledger, self.ledger.turn)
        self._emit(
            "analysis",
            analysis=analysis.model_dump(),
            closed_targets=closed,
            detector_issues=[i.id for i in flagged],
            rejected_ops=self.ledger.rejected_ops,
        )

    def _next_message(self) -> str | None:
        turn = self.questions_sent + 1
        chosen = select(self.ledger, self.policy, turn)
        self._emit(
            "selection",
            turn=turn,
            ranked=[c.__dict__ for c in candidates(self.ledger, self.policy)[:8]],
            chosen=[c.target for c in chosen],
        )
        if not chosen:
            return None
        message = self._phrase(chosen)
        self.last_targets = [c.target for c in chosen]
        self.ledger.record_questions(self.last_targets)
        self.history.append(Turn("agent", message))
        self.questions_sent += 1
        return message

    def _phrase(self, chosen: list[Candidate]) -> str:
        targets = "\n".join(f"{n}. [{c.kind}] {c.description}" for n, c in enumerate(chosen, 1))
        known = "\n".join(f"- {e.statement}" for e in self.ledger.entries) or "- nothing yet"
        messages = prompts.render(
            "ask",
            intent=self.ledger.intent,
            known=known,
            recent=self._transcript(last=RECENT_EXCHANGES * 2) or "(the interview starts now)",
            targets=targets,
        )
        result = self._structured(messages, Questions)
        if result is not None:
            return result.message.strip()
        return " ".join(f"Could you tell me more about {c.description}?" for c in chosen)

    def _structured(self, messages: list[dict[str, str]], schema: type[T]) -> T | None:
        """Call the model for JSON and validate it, retrying once with the error."""
        for attempt in range(2):
            raw = self.llm(messages, True)
            try:
                return schema.model_validate(json.loads(_strip_fence(raw)))
            except (json.JSONDecodeError, ValidationError) as error:
                self._emit("invalid_output", schema=schema.__name__, attempt=attempt, error=str(error)[:300])
                messages = messages + [
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": f"That reply was not valid ({str(error)[:200]}). "
                        "Reply again with the JSON object only.",
                    },
                ]
        return None

    def _transcript(self, last: int | None = None) -> str:
        turns = self.history[-last:] if last else self.history
        names = {"agent": "Analyst", "stakeholder": "Stakeholder"}
        return "\n".join(f"{names[t.role]}: {t.text}" for t in turns)

    def _emit(self, event: str, **data: Any) -> None:
        if self.trace is not None:
            self.trace({"event": event, "turn": self.questions_sent} | data)


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()
