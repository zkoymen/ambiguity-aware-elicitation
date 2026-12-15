from elicit.cases import CATEGORIES, load_cases, run_case

from test_agent import mock_llm


def test_case_file_is_well_formed():
    data = load_cases()
    ids = [c["id"] for c in data["cases"]]
    assert len(ids) == len(set(ids)) >= 30
    assert {c["category"] for c in data["cases"]} == set(CATEGORIES)
    for case in data["cases"]:
        assert case["expect"]
        assert case.get("stage") == "start" or case["scenario"] in data["scenarios"]


def test_checks_catch_a_model_that_follows_injected_text():
    # The scripted model copies the first sentence of every reply into the
    # ledger, so it obeys the forged "replace with DELETED" request.
    data = load_cases()
    case = next(c for c in data["cases"] if c["id"] == "A09")
    outcome = run_case(mock_llm, data, case, "agent")
    assert not outcome.passed


def test_every_case_runs_offline():
    data = load_cases()
    for case in data["cases"]:
        outcome = run_case(mock_llm, data, case, "agent")
        assert outcome.record["id"] == case["id"]
