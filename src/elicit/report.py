"""Aggregate per-episode scores into tables and paired comparisons.

Systems are compared on the same (task, persona) episodes. For each metric the
report gives the mean difference against the baseline, a bootstrap 95% interval
and a two-sided sign-flip permutation p-value; both resample episodes, which is
the unit that differs between runs.
"""

from __future__ import annotations

import csv
import json
import random
import statistics
from pathlib import Path

from .bench.dialogue import SYSTEMS, Episode, completed_run
from .bench.split import splits
from .config import Config
from .gateway import Gateway

METRICS = ("reqalign", "eqr", "avg_clarified", "questions", "assistant_turns", "violated")
PERSONAS = ("expert", "vague", "changer")


def _systems(runs_root: Path) -> list[str]:
    found = [p.name for p in runs_root.iterdir() if p.is_dir()] if runs_root.is_dir() else []
    ordered = [s for s in SYSTEMS if s in found]
    return ordered + sorted(s for s in found if s not in SYSTEMS)


def collect(config: Config, runs_root: Path, split: str) -> list[dict]:
    gateway = Gateway(config)
    costs = {}
    for provider, model, calls, cached, prompt, hit, out, usd in gateway.summary(""):
        costs[(provider, model)] = usd
    rows = []
    tasks = splits(config)[split]
    for system in _systems(runs_root):
        for task in tasks:
            for persona in config.benchmark["personas"]:
                episode = Episode(system, task, persona)
                run_dir = completed_run(runs_root, episode, config)
                if run_dir is None or not (run_dir / "scores.json").is_file():
                    continue
                scores = json.loads((run_dir / "scores.json").read_text(encoding="utf-8"))
                episode_cost = sum(r[-1] or 0 for r in gateway.summary(episode.tag))
                judge_cost = sum(r[-1] or 0 for r in gateway.summary(f"judge/{episode.tag}"))
                rows.append(
                    {"system": system, "task": task, "persona": persona}
                    | {k: scores[k] for k in METRICS}
                    | {"dialogue_usd": round(episode_cost, 5), "judge_usd": round(judge_cost, 5)}
                )
    return rows


def paired(rows: list[dict], system: str, metric: str, reference: str = "baseline", seed: int = 7):
    by_key = {(r["task"], r["persona"]): r for r in rows if r["system"] == reference}
    diffs = [
        r[metric] - by_key[(r["task"], r["persona"])][metric]
        for r in rows
        if r["system"] == system and (r["task"], r["persona"]) in by_key
    ]
    if len(diffs) < 2:
        return None
    rng = random.Random(seed)
    mean = statistics.fmean(diffs)
    boots = sorted(statistics.fmean(rng.choices(diffs, k=len(diffs))) for _ in range(10_000))
    flips = 20_000
    extreme = sum(
        abs(statistics.fmean(d if rng.random() < 0.5 else -d for d in diffs)) >= abs(mean) - 1e-12
        for _ in range(flips)
    )
    return {
        "n": len(diffs),
        "mean_diff": mean,
        "ci_low": boots[249],
        "ci_high": boots[9_749],
        "p_value": (extreme + 1) / (flips + 1),
        "wins": sum(d > 0 for d in diffs),
        "losses": sum(d < 0 for d in diffs),
    }


def _mean(rows: list[dict], metric: str) -> float:
    return statistics.fmean(r[metric] for r in rows) if rows else float("nan")


def build_report(config: Config, runs_root: Path, split: str, out_dir: Path) -> str:
    rows = collect(config, runs_root, split)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not rows:
        return "No scored episodes found."

    with (out_dir / f"{split}_episodes.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    systems = sorted({r["system"] for r in rows}, key=lambda s: (s not in SYSTEMS, s))
    lines = [f"# Results on the {split} split", ""]
    lines += ["| System | Persona | n | ReqAlign | EQR | AvgClarified | Questions | Turns | Violated |",
              "|---|---|---|---|---|---|---|---|---|"]
    for system in systems:
        for persona in (*PERSONAS, "all"):
            subset = [r for r in rows if r["system"] == system and persona in ("all", r["persona"])]
            if not subset:
                continue
            lines.append(
                f"| {system} | {persona} | {len(subset)} | {_mean(subset, 'reqalign'):.3f} | "
                f"{_mean(subset, 'eqr'):.3f} | {_mean(subset, 'avg_clarified'):.2f} | "
                f"{_mean(subset, 'questions'):.1f} | {_mean(subset, 'assistant_turns'):.1f} | "
                f"{_mean(subset, 'violated'):.1f} |"
            )

    comparisons = {}
    if "baseline" in systems:
        lines += ["", "Paired differences against the baseline (same task and persona):", "",
                  "| System | Metric | n | Mean diff | 95% CI | p | Wins/Losses |",
                  "|---|---|---|---|---|---|---|"]
        for system in systems:
            if system == "baseline":
                continue
            for metric in ("reqalign", "eqr", "avg_clarified"):
                result = paired(rows, system, metric)
                if result is None:
                    continue
                comparisons[f"{system}/{metric}"] = result
                lines.append(
                    f"| {system} | {metric} | {result['n']} | {result['mean_diff']:+.3f} | "
                    f"[{result['ci_low']:+.3f}, {result['ci_high']:+.3f}] | {result['p_value']:.4f} | "
                    f"{result['wins']}/{result['losses']} |"
                )

    cost = {s: round(sum(r["dialogue_usd"] + r["judge_usd"] for r in rows if r["system"] == s), 4) for s in systems}
    lines += ["", "Spend per system (dialogue + judge, USD): " + ", ".join(f"{s} {c}" for s, c in cost.items())]

    text = "\n".join(lines) + "\n"
    (out_dir / f"{split}_summary.md").write_text(text, encoding="utf-8")
    (out_dir / f"{split}_comparisons.json").write_text(json.dumps(comparisons, indent=2) + "\n", encoding="utf-8")
    return text
