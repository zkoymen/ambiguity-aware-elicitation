"""Run interviews with ReqClarifyBench's own dialogue runner.

Both systems go through the benchmark's `run_task` unchanged, so the user
simulator prompts, the mind-change protocol, the turn limit, the completion
markers and the output layout are exactly those of the published benchmark:

* baseline - the benchmark's own chat assistant (its prompts, our model);
* agent    - `ElicitationAgent`, plugged in as a replacement for the benchmark's
             assistant session class.

The runner talks to the providers through the Gateway: its `OpenAI` symbol is
replaced by a factory that returns a gateway-backed client.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

from ..agent import ElicitationAgent
from ..config import Config
from ..gateway import Gateway, salted, tagged
from ..selector import Policy
from .fetch import bench_root

SYSTEMS = ("baseline", "agent", "agent-noissues", "agent-k3")

# Agent variants. `agent-noissues` keeps the agenda but ignores every ambiguity,
# missing-detail and conflict issue; `agent-k3` asks about three targets per turn.
POLICIES = {
    "agent": Policy(),
    "agent-noissues": Policy(weight_conflict=0.0, weight_missing_detail=0.0, weight_vague=0.0),
    "agent-k3": Policy(questions_per_turn=3),
}
_IDEA_HEAD = "I currently have this preliminary idea:\n"
_FINAL_TAIL = "\n\nThis is the final turn."

_runner_lock = threading.Lock()
_runner: ModuleType | None = None


def load_runner() -> ModuleType:
    """Import conversation/run_dialogue_chat.py from the downloaded benchmark."""
    global _runner
    with _runner_lock:
        if _runner is None:
            path = bench_root() / "conversation" / "run_dialogue_chat.py"
            spec = importlib.util.spec_from_file_location("reqclarifybench_dialogue", path)
            module = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            spec.loader.exec_module(module)
            _runner = module
        return _runner


@dataclass(frozen=True)
class Episode:
    system: str
    task: str
    persona: str

    @property
    def tag(self) -> str:
        return f"{self.system}/{self.task}/{self.persona}"


def parse_assistant_prompt(prompt: str) -> tuple[str, str]:
    """Classify a prompt produced by the benchmark's `assistant_prompt`.

    Returns (kind, text) where kind is "start" (text is the product idea),
    "final" (text is the last answer) or "answer".
    """
    if prompt.startswith(_IDEA_HEAD):
        idea = prompt[len(_IDEA_HEAD):].split("\n\n", 1)[0]
        return "start", idea.strip()
    if _FINAL_TAIL in prompt:
        return "final", prompt.split(_FINAL_TAIL, 1)[0].strip()
    return "answer", prompt.strip()


def make_agent_session(gateway: Gateway, policy: Policy) -> type:
    """Build a drop-in replacement for the runner's ChatAssistantSession."""
    runner = load_runner()
    alias = gateway.config.roles["assistant"]
    temperature = gateway.config.sampling["assistant_temperature"]

    def llm(messages: list[dict[str, str]], json_mode: bool) -> str:
        options: dict[str, Any] = {"temperature": temperature, "max_tokens": 8192}
        if json_mode:
            options["response_format"] = {"type": "json_object"}
        return gateway.text(alias, messages, **options)

    class AgentSession:
        label = "Assistant"

        def __init__(self, client: Any, model: str, temperature: float, reasoning_effort: Any = None):
            self.model = model
            self.temperature = temperature
            self.reasoning_effort = None
            self.messages: list[dict[str, str]] = []
            self._trace_path: Path | None = None
            self.agent = ElicitationAgent(llm=llm, policy=policy, trace=self._trace)

        @property
        def effective_temperature(self) -> float:
            return self.temperature

        def effective(self, name: str) -> Any:
            return getattr(self, name, None)

        def _trace(self, record: dict[str, Any]) -> None:
            if self._trace_path is None:
                return
            with self._trace_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")

        def invoke(self, prompt: str, output_path: Path) -> tuple[str, dict[str, Any]]:
            # The runner only handles RuntimeError; anything else would abort the batch.
            try:
                return self._invoke(prompt, output_path)
            except RuntimeError:
                raise
            except Exception as error:
                raise RuntimeError(f"Agent turn failed: {error}") from error

        def _invoke(self, prompt: str, output_path: Path) -> tuple[str, dict[str, Any]]:
            self._trace_path = Path(output_path).parent / "agent_trace.jsonl"
            started = datetime.now(timezone.utc)
            kind, text = parse_assistant_prompt(prompt)
            if kind == "start":
                message = self.agent.start(text)
            elif kind == "answer":
                message = self.agent.reply(text)
            else:
                message = None
                document = self.agent.document(final_answer=text)

            if kind != "final" and message is None:
                document = self.agent.document()
            if message is None:
                reply = "\n".join(
                    [
                        runner.COMPLETE_MARKER,
                        runner.REQUIREMENT_START_MARKER,
                        document,
                        runner.REQUIREMENT_END_MARKER,
                    ]
                )
            else:
                reply = message

            self.messages += [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}]
            Path(output_path).write_text(reply + "\n", encoding="utf-8")
            (Path(output_path).parent / "agent_ledger.json").write_text(
                json.dumps(self.agent.ledger.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8"
            )
            metrics = {
                "started_at": started.isoformat(),
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "model": self.model,
                "temperature": self.temperature,
                "system": "agent",
            }
            return reply, metrics

        def replace_last_reply(self, reply: str) -> None:
            if self.messages and self.messages[-1]["role"] == "assistant":
                self.messages[-1]["content"] = reply

    return AgentSession


def _namespace(config: Config, episode: Episode, runs_root: Path) -> argparse.Namespace:
    bench = bench_root()
    return argparse.Namespace(
        rootdirpath=runs_root / episode.system,
        data_rootdir=bench / "data" / "reconstruction",
        persona_rootdir=bench / "persona",
        persona_type=episode.persona,
        max_turns=int(config.benchmark["max_turns"]),
        databench=config.benchmark["databench"],
        task_name=episode.task,
        startid=None,
        endid=None,
        output_dir=None,
        failed_tasks_file=None,
        force=False,
        assistant_model=config.roles["assistant"],
        user_model=config.roles["simulator"],
        assistant_temperature=config.sampling["assistant_temperature"],
        user_temperature=config.sampling["simulator_temperature"],
        assistant_reasoning_effort=None,
    )


def evaluate_root(runs_root: Path, episode: Episode, config: Config) -> Path:
    return (
        runs_root / episode.system / config.roles["assistant"] / config.benchmark["databench"]
        / episode.task / episode.persona / "evaluate"
    )


def completed_run(runs_root: Path, episode: Episode, config: Config) -> Path | None:
    return load_runner().find_completed_run(evaluate_root(runs_root, episode, config))


def run_episodes(
    gateway: Gateway,
    episodes: list[Episode],
    runs_root: Path,
    policy: Policy | None = None,
    workers: int = 3,
    attempts: int = 2,
    log: Callable[[str], None] | None = None,
) -> dict[Episode, Path | None]:
    """Run episodes that share one system; completed episodes are skipped."""
    systems = {e.system for e in episodes}
    if len(systems) > 1:
        raise ValueError("run_episodes takes episodes of one system at a time")
    log = log or benchmark_log
    runner = load_runner()
    config = gateway.config
    task_root = bench_root() / "data" / "reconstruction" / config.benchmark["databench"] / "tasks"

    # The runner reads these and records the base URL in run_config.json; the
    # actual requests go through the gateway.
    os.environ.setdefault("OPENAI_API_KEY", "unused")
    os.environ["OPENAI_BASE_URL"] = "gateway"

    original_openai = runner.OpenAI
    original_session = runner.ChatAssistantSession
    runner.OpenAI = lambda **_: gateway.client()
    (system,) = systems
    if system != "baseline":
        runner.ChatAssistantSession = make_agent_session(gateway, policy or POLICIES[system])

    def one(episode: Episode) -> Path | None:
        done = completed_run(runs_root, episode, config)
        if done is not None:
            return done
        args = _namespace(config, episode, runs_root)
        for attempt in range(1, attempts + 1):
            gateway.ensure_budget()
            with tagged(episode.tag), salted("" if attempt == 1 else f"retry-{attempt}"):
                code = runner.run_task(args, 0, task_root / episode.task)
            # The runner turns every error into a return code, including a budget
            # stop; surface that one so the whole batch halts.
            gateway.ensure_budget()
            done = completed_run(runs_root, episode, config)
            if code == 0 and done is not None:
                log(f"done   {episode.tag} -> {done.name}")
                return done
            log(f"failed {episode.tag} (attempt {attempt})")
        return None

    results: dict[Episode, Path | None] = {}
    log_path = runs_root / "dialogue.log"
    runs_root.mkdir(parents=True, exist_ok=True)
    try:
        with log_path.open("a", encoding="utf-8") as sink, contextlib.redirect_stdout(sink):
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                for episode, path in zip(episodes, pool.map(one, episodes)):
                    results[episode] = path
    finally:
        runner.OpenAI = original_openai
        runner.ChatAssistantSession = original_session
    return results


def benchmark_log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)
