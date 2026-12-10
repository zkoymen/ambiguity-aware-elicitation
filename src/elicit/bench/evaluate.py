"""Score finished interviews with ReqClarifyBench's evaluation scripts.

The three LLM-judged steps run in-process and unmodified:

    pair_QA_chat.py             split each assistant turn into atomic questions and
                                align them with the simulator's answer
    question_effective_eval.py  decide which ground-truth atomic requirements each
                                question clarified
    reqalign_eval.py            label every ground-truth atomic requirement as
                                covered, missing or violated in the final document

Only their `build_client` is replaced, so the judge model is reached through the
Gateway (thinking disabled, cached, metered). BERTScore is not computed: it needs
a local transformer model and the benchmark paper finds it far less sensitive
than ReqAlign.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from types import ModuleType

from ..gateway import Gateway, tagged
from .fetch import bench_root

_SCRIPTS = ("pair_QA_chat", "question_effective_eval", "reqalign_eval")
_modules: dict[str, ModuleType] = {}
_lock = threading.Lock()


def _module(name: str) -> ModuleType:
    with _lock:
        if name not in _modules:
            path = bench_root() / "evaluation" / f"{name}.py"
            spec = importlib.util.spec_from_file_location(f"reqclarifybench_{name}", path)
            module = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            spec.loader.exec_module(module)
            _modules[name] = module
        return _modules[name]


@dataclass
class Scores:
    questions: int
    effective_questions: int
    clarified_total: int
    eqr: float
    avg_clarified: float
    atomic_total: int
    covered: int
    missing: int
    violated: int
    reqalign: float
    assistant_turns: int


def atomic_path(task: str, databench: str) -> Path:
    return bench_root() / "data" / "reconstruction" / databench / "tasks" / task / "atomic.json"


def _run(name: str, argv: list[str], gateway: Gateway, judge: str) -> None:
    module = _module(name)
    module.build_client = lambda: gateway.client(judge)
    cwd = os.getcwd()
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = module.main(argv)
    finally:
        os.chdir(cwd)  # the scripts chdir into the benchmark root
    if code != 0:
        raise RuntimeError(f"{name} failed:\n{out.getvalue()[-2000:]}")


def evaluate_run(gateway: Gateway, run_dir: Path, task: str, tag: str = "") -> Scores:
    """Run the three judge steps (skipping finished ones) and return the scores."""
    config = gateway.config
    judge = config.roles["judge"]
    atomic = atomic_path(task, config.benchmark["databench"])
    run_dir = run_dir.resolve()

    with tagged(f"judge/{tag}" if tag else "judge"):
        if not (run_dir / "QA_pair.json").is_file():
            _run("pair_QA_chat", [str(run_dir), "--model", judge], gateway, judge)
        if not (run_dir / "check_Question_effective.json").is_file():
            _run(
                "question_effective_eval",
                [str(run_dir), "--model", judge, "--atomic-path", str(atomic), "--max-workers", "4"],
                gateway,
                judge,
            )
        if not (run_dir / "check_reqalign.json").is_file():
            _run(
                "reqalign_eval",
                [str(run_dir), "--model", judge, "--atomic-path", str(atomic), "--max-workers", "4"],
                gateway,
                judge,
            )
    scores = read_scores(run_dir)
    (run_dir / "scores.json").write_text(json.dumps(asdict(scores), indent=2) + "\n", encoding="utf-8")
    return scores


def read_scores(run_dir: Path) -> Scores:
    question_data = json.loads((run_dir / "check_Question_effective.json").read_text(encoding="utf-8"))
    questions = question_data["questions"]
    clarified = [len(q.get("covered_atomic_requirements") or []) for q in questions]
    effective = sum(int(bool(q.get("is_effective_question"))) for q in questions)

    reqalign_data = json.loads((run_dir / "check_reqalign.json").read_text(encoding="utf-8"))
    labels = [entry["label"] for item in reqalign_data for entry in item["coverage"]]
    score_of = {"fully_covered": 1, "missing": 0, "violated": -1}

    n_questions = len(questions)
    return Scores(
        questions=n_questions,
        effective_questions=effective,
        clarified_total=sum(clarified),
        eqr=effective / n_questions if n_questions else 0.0,
        avg_clarified=sum(clarified) / n_questions if n_questions else 0.0,
        atomic_total=len(labels),
        covered=labels.count("fully_covered"),
        missing=labels.count("missing"),
        violated=labels.count("violated"),
        reqalign=sum(score_of[label] for label in labels) / len(labels) if labels else 0.0,
        assistant_turns=len(list(run_dir.glob("assistant-*.txt"))),
    )
