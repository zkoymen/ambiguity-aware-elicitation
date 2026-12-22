from elicit.analysis import contradiction_kind, exact_sign_flip, quote_found, task_level


def test_contradictions_are_classified_by_the_quoted_passage():
    assert contradiction_kind("No specific colour palette is prescribed.") == "palette statement"
    assert contradiction_kind("There is no bookings list.") == "feature stated as absent or restricted"
    assert contradiction_kind("The quantity is zero or greater.") == "other"


def test_quotes_match_despite_case_punctuation_and_ellipsis():
    replies = "By cuisine, and maybe by diet. I haven't thought about sorting."
    assert quote_found("by cuisine ... by diet", replies)
    assert quote_found("I haven\u2019t thought about sorting", replies)
    assert not quote_found("by price", replies)


def test_exact_sign_flip_enumerates_every_assignment():
    assert exact_sign_flip([1.0, 1.0, 1.0]) == 2 / 8
    assert exact_sign_flip([1.0, -1.0]) == 1.0


def test_task_level_averages_personas_before_testing():
    rows = [
        {"system": s, "task": t, "persona": p, "reqalign": v}
        for s, t, p, v in [
            ("baseline", "a", "x", 0.2), ("baseline", "a", "y", 0.4), ("baseline", "b", "x", 0.5),
            ("agent", "a", "x", 0.4), ("agent", "a", "y", 0.4), ("agent", "b", "x", 0.4),
        ]
    ]
    result = task_level(rows, "agent", "reqalign")
    assert result["tasks"] == 2 and result["better_in"] == 1
    assert abs(result["mean_diff"]) < 1e-12
