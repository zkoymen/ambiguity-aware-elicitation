"""The requirement ledger: the agent's explicit memory of the interview.

The ledger holds three kinds of records:

* Areas: topics the interview should cover for this kind of product (the agenda).
* Entries: requirements the stakeholder has stated, with their revision history.
* Issues: open problems with an entry or an area (vague wording, missing detail,
  a conflict between answers) that a question could resolve.

The LLM only proposes changes; `Ledger.apply` validates them, so a malformed or
manipulated analysis cannot silently rewrite what the stakeholder said.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

from .schemas import Analysis, Plan

IssueKind = Literal["vague", "missing_detail", "conflict"]
AreaStatus = Literal["open", "covered", "declined"]


@dataclass
class Area:
    name: str
    importance: int
    status: AreaStatus = "open"
    asked: int = 0


@dataclass
class Entry:
    id: str
    area: str
    statement: str
    evidence: list[str] = field(default_factory=list)
    turn: int = 0
    history: list[str] = field(default_factory=list)


@dataclass
class Issue:
    id: str
    kind: IssueKind
    target: str  # entry id or area name
    detail: str
    importance: int
    asked: int = 0
    resolved: bool = False


@dataclass
class Ledger:
    intent: str = ""
    areas: list[Area] = field(default_factory=list)
    entries: list[Entry] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    turn: int = 0
    rejected_ops: int = 0

    # -- construction --------------------------------------------------------

    @classmethod
    def from_plan(cls, intent: str, plan: Plan, max_areas: int = 12) -> "Ledger":
        seen: set[str] = set()
        areas = []
        for item in plan.areas:
            key = item.name.strip().casefold()
            if not key or key in seen:
                continue
            seen.add(key)
            areas.append(Area(name=item.name.strip(), importance=_clamp(item.importance)))
            if len(areas) == max_areas:
                break
        return cls(intent=intent, areas=areas)

    # -- lookups -------------------------------------------------------------

    def entry(self, entry_id: str) -> Entry | None:
        return next((e for e in self.entries if e.id == entry_id), None)

    def area(self, name: str) -> Area | None:
        key = name.strip().casefold()
        return next((a for a in self.areas if a.name.casefold() == key), None)

    def open_issues(self) -> list[Issue]:
        return [i for i in self.issues if not i.resolved]

    def _next_id(self, prefix: str, existing: list[str]) -> str:
        numbers = [int(x[len(prefix):]) for x in existing if x[len(prefix):].isdigit()]
        return f"{prefix}{max(numbers, default=0) + 1}"

    # -- updates -------------------------------------------------------------

    def record_questions(self, targets: list[str]) -> None:
        """Count a question against each target (an issue id or an area name)."""
        for target in targets:
            issue = next((i for i in self.issues if i.id == target), None)
            if issue is not None:
                issue.asked += 1
                continue
            area = self.area(target)
            if area is not None:
                area.asked += 1

    def close_unproductive(self, targets: list[str]) -> list[str]:
        """Close the targets of the last question when the answer added nothing.

        An answer such as "I haven't considered that" or "either is fine" yields no
        new or revised requirement. Asking again is unlikely to do better, so the
        area is marked declined or the issue resolved.
        """
        productive = any(e.turn == self.turn for e in self.entries)
        if productive:
            return []
        closed = []
        for target in targets:
            issue = next((i for i in self.issues if i.id == target and not i.resolved), None)
            if issue is not None:
                issue.resolved = True
                closed.append(target)
                continue
            area = self.area(target)
            if area is not None and area.status == "open":
                area.status = "declined"
                closed.append(target)
        return closed

    def apply(self, analysis: Analysis) -> None:
        self.turn += 1

        for update in analysis.new_requirements:
            statement = update.statement.strip()
            if not statement:
                self.rejected_ops += 1
                continue
            area = self.area(update.area)
            entry = Entry(
                id=self._next_id("R", [e.id for e in self.entries]),
                area=area.name if area else update.area.strip() or "general",
                statement=statement,
                evidence=[update.evidence.strip()] if update.evidence.strip() else [],
                turn=self.turn,
            )
            self.entries.append(entry)

        for change in analysis.revised_requirements:
            entry = self.entry(change.id)
            statement = change.statement.strip()
            if entry is None or not statement or statement == entry.statement:
                self.rejected_ops += 1
                continue
            entry.history.append(entry.statement)
            entry.statement = statement
            entry.turn = self.turn
            if change.evidence.strip():
                entry.evidence.append(change.evidence.strip())

        for issue_id in analysis.resolved_issues:
            issue = next((i for i in self.issues if i.id == issue_id), None)
            if issue is None:
                self.rejected_ops += 1
                continue
            issue.resolved = True

        for new in analysis.new_issues:
            target = new.target.strip()
            if self.entry(target) is None and self.area(target) is None:
                self.rejected_ops += 1
                continue
            duplicate = any(
                i.target == target and i.kind == new.kind and not i.resolved for i in self.issues
            )
            if duplicate:
                continue
            self.issues.append(
                Issue(
                    id=self._next_id("I", [i.id for i in self.issues]),
                    kind=new.kind,
                    target=target,
                    detail=new.detail.strip(),
                    importance=_clamp(new.importance),
                )
            )

        for name in analysis.covered_areas:
            area = self.area(name)
            if area is not None and area.status == "open":
                area.status = "covered"
        for name in analysis.declined_areas:
            area = self.area(name)
            if area is not None:
                area.status = "declined"
                for issue in self.issues:
                    if issue.target == area.name:
                        issue.resolved = True

    # -- views ---------------------------------------------------------------

    def to_prompt(self) -> dict:
        """Compact view of the ledger for prompts."""
        return {
            "areas": [
                {"name": a.name, "importance": a.importance, "status": a.status} for a in self.areas
            ],
            "requirements": [
                {"id": e.id, "area": e.area, "statement": e.statement}
                | ({"previously": e.history} if e.history else {})
                for e in self.entries
            ],
            "open_issues": [
                {"id": i.id, "kind": i.kind, "target": i.target, "detail": i.detail}
                for i in self.open_issues()
            ],
        }

    def to_dict(self) -> dict:
        return asdict(self)


def _clamp(value: int) -> int:
    return max(1, min(3, int(value)))
