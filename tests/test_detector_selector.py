from elicit.detector import flag_vague_entries, vague_terms
from elicit.ledger import Area, Entry, Issue, Ledger
from elicit.selector import Policy, candidates, select


def test_vague_terms_found():
    assert vague_terms("The page should load fast and look modern.") == ["fast", "modern"]


def test_numbers_make_a_statement_specific():
    assert vague_terms("Show at most 10 results, fast.") == []


def test_no_false_positive_on_clear_statement():
    assert vague_terms("The search accepts a stock code or a company name.") == []


def test_detector_flags_only_current_turn_entries():
    ledger = Ledger(areas=[Area("Look", 2)])
    ledger.entries = [Entry("R1", "Look", "A clean layout.", turn=1), Entry("R2", "Look", "A nice header.", turn=2)]
    added = flag_vague_entries(ledger, turn=2)
    assert [i.target for i in added] == ["R2"]
    assert added[0].importance == 2


def test_conflicts_outrank_open_areas():
    ledger = Ledger(areas=[Area("Search", 3)])
    ledger.entries = [Entry("R1", "Search", "Search by code.")]
    ledger.issues = [Issue("I1", "conflict", "R1", "code or name?", importance=3)]
    ranked = candidates(ledger, Policy())
    assert ranked[0].target == "I1"


def test_redundancy_cost_lowers_repeated_targets():
    ledger = Ledger(areas=[Area("Search", 2), Area("Style", 2)])
    ledger.areas[0].asked = 1
    ranked = candidates(ledger, Policy())
    assert ranked[0].target == "Style"


def test_targets_are_dropped_after_max_asks():
    ledger = Ledger(areas=[Area("Search", 3)])
    ledger.areas[0].asked = 2
    assert candidates(ledger, Policy()) == []


def test_stop_rule_waits_for_min_turns():
    ledger = Ledger(areas=[Area("Style", 1)])
    policy = Policy(stop_threshold=2.0, min_turns=3)
    assert [c.target for c in select(ledger, policy, turn=1)] == ["Style"]
    assert select(ledger, policy, turn=3) == []


def test_questions_per_turn_limits_targets():
    ledger = Ledger(areas=[Area("A", 3), Area("B", 3), Area("C", 3)])
    assert len(select(ledger, Policy(questions_per_turn=2), turn=1)) == 2
