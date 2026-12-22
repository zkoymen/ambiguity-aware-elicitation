"""Post-hoc analysis of scored interviews.

Reads the dialogue runs, decision traces, ledgers and judge outputs that `run`
and `evaluate` left behind and writes results/<split>_analysis.{md,json}. No
model is called. The tables answer questions the summary tables do not:

* how the systems compare with each other, per persona and per task;
* how much of the documents' coverage was clarified in the interview and how much
  the interviewer filled in on its own;
* which kinds of question target were asked about and how often they paid off;
* why interviews ended;
* what the contradicted requirements have in common.
"""

from __future__ import annotations

import itertools
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from .bench.dialogue import SYSTEMS, Episode, completed_run
from .bench.split import splits
from .config import Config
from .report import collect, paired

VISUAL_AREA = re.compile(r"visual (design|style|theme|identity)|palette|typograph", re.IGNORECASE)
PALETTE = re.compile(r"colou?r|palette|typeface", re.IGNORECASE)
ABSENCE = re.compile(r"\b(no|not|only|none|never)\b|without|out of scope|exclu", re.IGNORECASE)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def contradiction_kind(evidence: str) -> str:
    """Class of a contradicted requirement, from the document passage the judge quoted."""
    if PALETTE.search(evidence):
        return "palette statement"
    if ABSENCE.search(evidence):
        return "feature stated as absent or restricted"
    return "other"


def quote_found(quote: str, replies: str) -> bool:
    """Whether every part of an evidence quote occurs in the stakeholder's replies."""
    haystack = _plain(replies)
    return all(_plain(part) in haystack for part in re.split(r"\.\.\.|…", quote))


def exact_sign_flip(diffs: list[float]) -> float:
    """Two-sided exact sign-flip permutation p-value; practical up to about 20 values."""
    observed = abs(sum(diffs))
    signs = itertools.product((1, -1), repeat=len(diffs))
    extreme = sum(abs(sum(s * d for s, d in zip(row, diffs))) >= observed - 1e-12 for row in signs)
    return extreme / 2 ** len(diffs)


def task_level(rows: list[dict], system: str, metric: str, reference: str = "baseline") -> dict:
    """Difference per task, averaged over personas, with an exact permutation test."""
    base = {(r["task"], r["persona"]): r[metric] for r in rows if r["system"] == reference}
    per_task = defaultdict(list)
    for r in rows:
        key = (r["task"], r["persona"])
        if r["system"] == system and key in base:
            per_task[r["task"]].append(r[metric] - base[key])
    diffs = [statistics.fmean(v) for v in per_task.values()]
    return {
        "tasks": len(diffs),
        "mean_diff": statistics.fmean(diffs),
        "p_value": exact_sign_flip(diffs),
        "better_in": sum(d > 0 for d in diffs),
    }


def _contradictions(run_dir: Path) -> Counter:
    kinds: Counter = Counter()
    for item in _load(run_dir / "check_reqalign.json"):
        for entry in item["coverage"]:
            if entry["label"] == "violated":
                kinds[contradiction_kind(entry.get("evidence") or "")] += 1
    return kinds


def _coverage_sources(run_dir: Path) -> dict[str, float]:
    """Split the covered requirements into those a question clarified and the rest."""
    clarified = {
        a["atomic_requirement"].strip()
        for q in _load(run_dir / "check_Question_effective.json")["questions"]
        for a in q.get("covered_atomic_requirements") or []
    }
    labels = [
        (e["atomic_requirement"].strip() in clarified, e["label"] == "fully_covered")
        for item in _load(run_dir / "check_reqalign.json")
        for e in item["coverage"]
    ]
    total = len(labels)
    return {
        "clarified": sum(known for known, _ in labels) / total,
        "covered": sum(covered for _, covered in labels) / total,
        "covered_clarified": sum(known and covered for known, covered in labels) / total,
        "covered_other": sum(covered and not known for known, covered in labels) / total,
        "words": len((run_dir / "final_requirements.md").read_text(encoding="utf-8").split()),
    }


def _distinct_by_round(run_dir: Path, rounds: int) -> list[int]:
    """Distinct atomic requirements clarified up to each round."""
    questions = _load(run_dir / "check_Question_effective.json")["questions"]
    seen: set[str] = set()
    curve = []
    for number in range(1, rounds + 1):
        for q in questions:
            if q["round"] == number:
                seen.update(a["atomic_id"] for a in q.get("covered_atomic_requirements") or [])
        curve.append(len(seen))
    return curve


def _interviews(run_dirs: dict[Episode, Path]) -> dict:
    """What the traces and ledgers of one agent variant show."""
    asked: Counter = Counter()
    judged = defaultdict(lambda: [0, 0, 0])
    proposed: Counter = Counter()
    visual: Counter = Counter()
    question_turns, never_asked = [], []
    stopped = detector = rejected = quotes = found = invalid = 0

    for run_dir in run_dirs.values():
        lines = (run_dir / "agent_trace.jsonl").read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in lines]
        selections = [e for e in events if e["event"] == "selection"]
        analyses = [e for e in events if e["event"] == "analysis"]
        asked_turns = [e for e in selections if e["chosen"]]
        question_turns.append(len(asked_turns))
        stopped += not selections[-1]["chosen"]
        invalid += sum(e["event"] == "invalid_output" for e in events)

        kinds_of_turn = {}
        for event in asked_turns:
            kind = {c["target"]: c["kind"] for c in event["ranked"]}
            kinds_of_turn[event["turn"]] = [kind[t] for t in event["chosen"]]
            asked.update(kinds_of_turn[event["turn"]])
        for q in _load(run_dir / "check_Question_effective.json")["questions"]:
            kinds = set(kinds_of_turn.get(q["round"], []))
            if len(kinds) == 1:  # a message about several kinds cannot be attributed
                cell = judged[kinds.pop()]
                cell[0] += 1
                cell[1] += bool(q["is_effective_question"])
                cell[2] += len(q.get("covered_atomic_requirements") or [])

        for event in analyses:
            detector += len(event["detector_issues"])
            proposed.update(i["kind"] for i in event["analysis"]["new_issues"])
        rejected += analyses[-1]["rejected_ops"]

        ledger = _load(run_dir / "agent_ledger.json")
        never_asked.append(sum(a["status"] == "open" and a["asked"] == 0 for a in ledger["areas"]))
        reached = any(a["asked"] > 0 for a in ledger["areas"] if VISUAL_AREA.search(a["name"]))
        palette = _contradictions(run_dir)["palette statement"] > 0
        visual[("asked" if reached else "not asked", "contradicted" if palette else "clean")] += 1

        replies = " ".join(p.read_text(encoding="utf-8") for p in run_dir.glob("user-simulator-*.txt"))
        for entry in ledger["entries"]:
            for quote in entry["evidence"]:
                quotes += 1
                found += quote_found(quote, replies)

    return {
        "episodes": len(run_dirs),
        "question_turns": statistics.fmean(question_turns),
        "stopped_by_rule": stopped,
        "targets": dict(asked),
        "by_target": {
            k: {"questions": n, "eqr": e / n, "avg_clarified": c / n} for k, (n, e, c) in judged.items()
        },
        "issues_from_model": dict(proposed),
        "issues_from_detector": detector,
        "rejected_changes": rejected,
        "invalid_outputs": invalid,
        "areas_never_asked": statistics.fmean(never_asked),
        "visual_area": {f"{a}, {b}": n for (a, b), n in visual.items()},
        "quotes": quotes,
        "quotes_found": found,
    }


def build_analysis(config: Config, runs_root: Path, split: str, out_dir: Path) -> str:
    rows = collect(config, runs_root, split)
    personas = config.benchmark["personas"]
    rounds = int(config.benchmark["max_turns"])
    dirs: dict[str, dict[Episode, Path]] = {}
    for system in SYSTEMS:
        episodes = [Episode(system, t, p) for t in splits(config)[split] for p in personas]
        found = {e: completed_run(runs_root, e, config) for e in episodes}
        scored = {e: d for e, d in found.items() if d is not None and (d / "scores.json").is_file()}
        if scored:
            dirs[system] = scored
    agents = [s for s in dirs if s != "baseline"]

    data: dict = {"pairs": {}, "personas": {}, "tasks": {}, "contradictions": {}, "interviews": {}, "curve": {}}
    data["coverage"] = {}
    for system in agents:
        if system != "agent":
            for metric in ("reqalign", "eqr"):
                data["pairs"][f"{system}/{metric}"] = paired(rows, system, metric, reference="agent")
        data["tasks"][system] = task_level(rows, system, "reqalign")
        for persona in personas:
            subset = [r for r in rows if r["persona"] == persona]
            data["personas"][f"{system}/{persona}"] = paired(subset, system, "reqalign")
        data["interviews"][system] = _interviews(dirs[system])
    for system, runs in dirs.items():
        data["contradictions"][system] = dict(sum((_contradictions(d) for d in runs.values()), Counter()))
        sources = {e: _coverage_sources(d) for e, d in runs.items()}
        for persona in ("all", *personas):
            subset = [v for e, v in sources.items() if persona in ("all", e.persona)]
            data["coverage"][f"{system}/{persona}"] = {
                key: statistics.fmean(v[key] for v in subset) for key in subset[0]
            }
        curves = [_distinct_by_round(d, rounds) for d in runs.values()]
        data["curve"][system] = [statistics.fmean(c) for c in zip(*curves)]

    text = _render(split, data)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{split}_analysis.md").write_text(text, encoding="utf-8")
    (out_dir / f"{split}_analysis.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return text


def _pair_row(name: str, r: dict) -> str:
    return (
        f"| {name} | {r['n']} | {r['mean_diff']:+.3f} | [{r['ci_low']:+.3f}, {r['ci_high']:+.3f}] | "
        f"{r['p_value']:.4f} | {r['wins']}/{r['losses']} |"
    )


def _render(split: str, data: dict) -> str:
    pair_head = ["| Comparison | n | Mean diff | 95% CI | p | Wins/Losses |", "|---|---|---|---|---|---|"]
    out = [f"# Analysis of the {split} split", "", "Computed from the stored runs; no model calls.", ""]

    out += ["## Agent variants against the full agent", "", *pair_head]
    out += [_pair_row(name, r) for name, r in data["pairs"].items()]
    out += ["", "## ReqAlign against the baseline, by persona", "", *pair_head]
    out += [_pair_row(name, r) for name, r in data["personas"].items()]

    out += ["", "## ReqAlign against the baseline, by task", "",
            "Personas averaged within each task; exact sign-flip test over tasks.", "",
            "| System | Tasks | Mean diff | p | Better in |", "|---|---|---|---|---|"]
    out += [
        f"| {s} | {r['tasks']} | {r['mean_diff']:+.3f} | {r['p_value']:.4f} | {r['better_in']} |"
        for s, r in data["tasks"].items()
    ]

    out += ["", "## Where the documents' coverage comes from", "",
            "Shares of the ground-truth atomic requirements. `Clarified` means the judge credited at least",
            "one question with it; `covered, not clarified` is what the interviewer wrote without that.", "",
            "| System | Clarified | Covered | Covered, clarified | Covered, not clarified | Words |",
            "|---|---|---|---|---|---|"]
    out += [
        f"| {s} | {r['clarified']:.3f} | {r['covered']:.3f} | {r['covered_clarified']:.3f} | "
        f"{r['covered_other']:.3f} | {r['words']:.0f} |"
        for s, r in data["coverage"].items()
    ]
    out += ["", "Distinct atomic requirements clarified per interview: "
            + ", ".join(f"{s} {c[-1]:.1f}" for s, c in data["curve"].items()) + "."]

    out += ["", "## Interviews", "",
            "| System | Question turns | Ended by the stop rule | Agenda areas never asked | "
            "Issues from the model | Issues from the rules | Rejected changes | Invalid outputs |",
            "|---|---|---|---|---|---|---|---|"]
    for s, r in data["interviews"].items():
        issues = sum(r["issues_from_model"].values())
        out.append(
            f"| {s} | {r['question_turns']:.1f} | {r['stopped_by_rule']}/{r['episodes']} | "
            f"{r['areas_never_asked']:.2f} | {issues} | {r['issues_from_detector']} | "
            f"{r['rejected_changes']} | {r['invalid_outputs']} |"
        )

    out += ["", "## Questions by target", "",
            "`Selected` counts targets chosen by the selector. The scores cover the atomic questions the",
            "judge found in messages about a single kind of target.", "",
            "| System | Target | Selected | Atomic questions | EQR | AvgClarified |", "|---|---|---|---|---|---|"]
    for s, r in data["interviews"].items():
        for kind, count in sorted(r["targets"].items(), key=lambda x: -x[1]):
            cell = r["by_target"].get(kind)
            if cell is None:
                out.append(f"| {s} | {kind} | {count} | 0 | | |")
                continue
            out.append(
                f"| {s} | {kind} | {count} | {cell['questions']} | {cell['eqr']:.3f} | {cell['avg_clarified']:.2f} |"
            )

    kinds = ["palette statement", "feature stated as absent or restricted", "other"]
    out += ["", "## Contradicted requirements", "",
            "Classified by the document passage the judge quoted.", "",
            "| System | Total | " + " | ".join(k.capitalize() for k in kinds) + " |", "|---|---|---|---|---|"]
    for s, counts in data["contradictions"].items():
        out.append(f"| {s} | {sum(counts.values())} | " + " | ".join(str(counts.get(k, 0)) for k in kinds) + " |")
    out += ["", "Interviews by whether the visual style area was asked about and whether a palette statement",
            "contradicted the ground truth:", ""]
    for s, r in data["interviews"].items():
        out.append(f"* {s}: " + "; ".join(f"{k} {n}" for k, n in sorted(r["visual_area"].items())))

    out += ["", "## Evidence quotes", "", "Quotes stored in the ledger that occur in the stakeholder's replies",
            "(ignoring case and punctuation):", ""]
    out += [f"* {s}: {r['quotes_found']} of {r['quotes']}" for s, r in data["interviews"].items()]
    return "\n".join(out) + "\n"
