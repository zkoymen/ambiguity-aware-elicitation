from elicit.ledger import Ledger
from elicit.schemas import Analysis, Plan


def make_ledger() -> Ledger:
    plan = Plan.model_validate(
        {
            "areas": [
                {"name": "Search", "importance": 3},
                {"name": "search", "importance": 2},  # duplicate, different case
                {"name": "Visual style", "importance": 1},
            ]
        }
    )
    return Ledger.from_plan("a stock report dashboard", plan)


def test_plan_deduplicates_areas():
    ledger = make_ledger()
    assert [a.name for a in ledger.areas] == ["Search", "Visual style"]


def test_new_requirements_get_sequential_ids():
    ledger = make_ledger()
    ledger.apply(
        Analysis.model_validate(
            {
                "new_requirements": [
                    {"area": "search", "statement": "Search by stock code.", "evidence": "by code"},
                    {"area": "Search", "statement": "Search by company name."},
                ]
            }
        )
    )
    assert [e.id for e in ledger.entries] == ["R1", "R2"]
    assert ledger.entries[0].area == "Search"  # resolved to the planned area name
    assert ledger.entries[0].evidence == ["by code"]


def test_revision_keeps_history():
    ledger = make_ledger()
    ledger.apply(Analysis.model_validate({"new_requirements": [{"area": "Visual style", "statement": "Dark theme."}]}))
    ledger.apply(Analysis.model_validate({"revised_requirements": [{"id": "R1", "statement": "Light theme."}]}))
    entry = ledger.entry("R1")
    assert entry.statement == "Light theme."
    assert entry.history == ["Dark theme."]


def test_invalid_operations_are_rejected_not_applied():
    ledger = make_ledger()
    ledger.apply(
        Analysis.model_validate(
            {
                "revised_requirements": [{"id": "R9", "statement": "x"}],
                "resolved_issues": ["I7"],
                "new_issues": [{"kind": "vague", "target": "nowhere", "detail": "x"}],
                "new_requirements": [{"area": "Search", "statement": "   "}],
            }
        )
    )
    assert ledger.entries == [] and ledger.issues == []
    assert ledger.rejected_ops == 4


def test_declining_an_area_closes_its_issues():
    ledger = make_ledger()
    ledger.apply(
        Analysis.model_validate(
            {"new_issues": [{"kind": "missing_detail", "target": "Visual style", "detail": "colours"}]}
        )
    )
    ledger.apply(Analysis.model_validate({"declined_areas": ["visual style"]}))
    assert ledger.area("Visual style").status == "declined"
    assert ledger.open_issues() == []


def test_duplicate_open_issue_is_ignored():
    ledger = make_ledger()
    issue = {"kind": "missing_detail", "target": "Search", "detail": "which fields"}
    ledger.apply(Analysis.model_validate({"new_issues": [issue]}))
    ledger.apply(Analysis.model_validate({"new_issues": [issue]}))
    assert len(ledger.issues) == 1
