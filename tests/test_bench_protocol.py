"""Checks against the downloaded benchmark; skipped when it is not installed."""

import pytest

from elicit.bench.fetch import BENCH_ROOT

pytestmark = pytest.mark.skipif(
    not (BENCH_ROOT / "conversation").is_dir(), reason="run `python -m elicit fetch` first"
)


def test_prompt_parser_matches_benchmark_prompts():
    from elicit.bench.dialogue import load_runner, parse_assistant_prompt

    runner = load_runner()
    idea = "Please help me build a stock-report dashboard."
    assert parse_assistant_prompt(runner.assistant_prompt(idea, None, False)) == ("start", idea)
    assert parse_assistant_prompt(runner.assistant_prompt(idea, "Use codes.", False)) == ("answer", "Use codes.")
    assert parse_assistant_prompt(runner.assistant_prompt(idea, "Use codes.", True)) == ("final", "Use codes.")


def test_agent_reply_satisfies_the_completion_format():
    from elicit.bench.dialogue import load_runner

    runner = load_runner()
    reply = "\n".join(
        [runner.COMPLETE_MARKER, runner.REQUIREMENT_START_MARKER, "# Requirements\n\n- x", runner.REQUIREMENT_END_MARKER]
    )
    assert runner.extract_requirement_document(reply).startswith("# Requirements")


def test_split_is_fixed_and_disjoint():
    from elicit.bench.split import splits
    from elicit.config import load_config

    parts = splits(load_config())
    assert len(parts["dev"]) == 5 and len(parts["test"]) == 15
    assert not set(parts["dev"]) & set(parts["test"])
    assert parts == splits(load_config())
