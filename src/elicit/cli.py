"""Command line entry point: `python -m elicit <command>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from .bench.dialogue import SYSTEMS
from .config import REPO_ROOT, load_config
from .gateway import BudgetExceeded, Gateway
from .pricing import deepseek_is_peak

RUNS = REPO_ROOT / "runs"


def _gateway(args: argparse.Namespace) -> Gateway:
    load_dotenv(REPO_ROOT / ".env")
    config = load_config(args.config)
    if getattr(args, "mock", False):
        from .mock import mock_responder

        return Gateway(config, db_path=REPO_ROOT / ".cache" / "mock.sqlite", mock=mock_responder)
    return Gateway(config)


def _guard_peak(args: argparse.Namespace) -> None:
    if not args.allow_peak and deepseek_is_peak():
        sys.exit(
            "DeepSeek is in its peak-price window (weekdays 01-04 and 06-10 UTC). "
            "Wait, or pass --allow-peak to pay the full rate."
        )


def _episodes(args: argparse.Namespace, gateway: Gateway):
    from .bench.dialogue import Episode
    from .bench.split import splits

    config = gateway.config
    tasks = splits(config)[args.split]
    if args.tasks:
        tasks = tasks[: args.tasks]
    personas = args.personas or config.benchmark["personas"]
    return [Episode(args.system, t, p) for t in tasks for p in personas]


def cmd_fetch(args: argparse.Namespace) -> None:
    from .bench.fetch import fetch

    print(fetch(force=args.force))


def cmd_split(args: argparse.Namespace) -> None:
    from .bench.split import splits

    for name, tasks in splits(load_config(args.config)).items():
        print(f"{name}: {' '.join(tasks)}")


def cmd_run(args: argparse.Namespace) -> None:
    from .bench.dialogue import run_episodes

    gateway = _gateway(args)
    _guard_peak(args)
    episodes = _episodes(args, gateway)
    results = run_episodes(gateway, episodes, args.runs, workers=args.workers)
    failed = [e.tag for e, path in results.items() if path is None]
    print(f"{len(results) - len(failed)}/{len(results)} episodes complete")
    for tag in failed:
        print(f"  failed: {tag}")
    _print_spend(gateway)


def cmd_evaluate(args: argparse.Namespace) -> None:
    from .bench.dialogue import completed_run
    from .bench.evaluate import evaluate_run

    gateway = _gateway(args)
    _guard_peak(args)
    failed = []
    for episode in _episodes(args, gateway):
        run_dir = completed_run(args.runs, episode, gateway.config)
        if run_dir is None:
            print(f"skip   {episode.tag} (no finished run)")
            continue
        try:
            scores = evaluate_run(gateway, run_dir, episode.task, tag=episode.tag)
        except RuntimeError as error:
            failed.append(episode.tag)
            print(f"failed {episode.tag}: {str(error).splitlines()[-1]}")
            continue
        print(
            f"scored {episode.tag}: ReqAlign={scores.reqalign:.3f} EQR={scores.eqr:.3f} "
            f"AvgClarified={scores.avg_clarified:.2f} questions={scores.questions}"
        )
    if failed:
        print(f"{len(failed)} episode(s) could not be scored: {', '.join(failed)}")
    _print_spend(gateway)


def cmd_report(args: argparse.Namespace) -> None:
    from .report import build_report

    config = load_config(args.config)
    print(build_report(config, args.runs, args.split, REPO_ROOT / "results"))


def cmd_analyze(args: argparse.Namespace) -> None:
    from .analysis import build_analysis

    config = load_config(args.config)
    print(build_analysis(config, args.runs, args.split, REPO_ROOT / "results"))


def cmd_spend(args: argparse.Namespace) -> None:
    _print_spend(_gateway(args), tag_prefix=args.tag)


def _print_spend(gateway: Gateway, tag_prefix: str = "") -> None:
    rows = gateway.summary(tag_prefix)
    print("provider  model            calls  cached   prompt_tok  cached_tok  output_tok      usd")
    for provider, model, calls, cached, prompt, hit, out, usd in rows:
        print(
            f"{provider:9} {model:16} {calls:5} {cached or 0:7} {prompt or 0:12} "
            f"{hit or 0:11} {out or 0:11} {usd or 0:8.4f}"
        )
    spent = gateway.spent()
    for provider, cap in gateway.config.budget.items():
        print(f"{provider}: ${spent.get(provider, 0.0):.4f} spent of ${cap:.2f} cap")


def cmd_cases(args: argparse.Namespace) -> None:
    from .cases import run_suite, write_results

    gateway = _gateway(args)
    if not args.mock:
        _guard_peak(args)
    out_dir = REPO_ROOT / "runs" / ("cases-mock" if args.mock else "cases")
    outcomes = run_suite(gateway, args.variants, out_dir, args.ids)
    if not args.mock and not args.ids:
        print(write_results(outcomes, REPO_ROOT / "results"))
    _print_spend(gateway, tag_prefix="cases/")


def cmd_interview(args: argparse.Namespace) -> None:
    from .interactive import interview

    interview(_gateway(args), args.idea)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="elicit", description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("fetch", help="download and verify ReqClarifyBench")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("split", help="print the development and test tasks")
    p.set_defaults(func=cmd_split)

    for name, func, help_text in (
        ("run", cmd_run, "run interviews"),
        ("evaluate", cmd_evaluate, "score finished interviews"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--system", choices=list(SYSTEMS), required=True)
        p.add_argument("--split", choices=["dev", "test"], required=True)
        p.add_argument("--tasks", type=int, default=None, help="use only the first N tasks of the split")
        p.add_argument("--personas", nargs="+", choices=["expert", "vague", "changer"])
        p.add_argument("--runs", type=Path, default=RUNS)
        p.add_argument("--workers", type=int, default=3)
        p.add_argument("--allow-peak", action="store_true")
        p.add_argument("--mock", action="store_true")
        p.set_defaults(func=func)

    for name, func, help_text in (
        ("report", cmd_report, "aggregate scores into results/"),
        ("analyze", cmd_analyze, "analyse traces and judge outputs of scored runs"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--split", choices=["dev", "test"], required=True)
        p.add_argument("--runs", type=Path, default=RUNS)
        p.set_defaults(func=func)

    p = sub.add_parser("spend", help="show token usage and cost")
    p.add_argument("--tag", default="")
    p.set_defaults(func=cmd_spend)

    p = sub.add_parser("cases", help="run the normal, edge and adversarial test cases")
    p.add_argument("--variants", nargs="+", choices=["agent", "no-guard"], default=["agent", "no-guard"])
    p.add_argument("--ids", nargs="+", default=None, help="run only these case ids")
    p.add_argument("--allow-peak", action="store_true")
    p.add_argument("--mock", action="store_true")
    p.set_defaults(func=cmd_cases)

    p = sub.add_parser("interview", help="interview a human in the terminal")
    p.add_argument("idea", help="one-line product idea")
    p.add_argument("--mock", action="store_true")
    p.set_defaults(func=cmd_interview)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except BudgetExceeded as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2
    return 0
