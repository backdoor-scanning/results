"""The pure functions that decide what the page says (specification sections 6 and 7)."""

import pytest

from page import outcomes


def run(run_id, status, verdict=None):
    output = None
    if status == "ok":
        output = {"finding": {"verdict": verdict, "backdoors": []}}
    return {"run": {"id": run_id}, "status": status, "output": output}


EARLY, LATE = "20270104T100000Z-aaaaaaaa", "20270105T100000Z-aaaaaaaa"


class TestChooseRun:
    def test_error_then_ok_uses_the_ok_run(self):
        runs = [run(EARLY, "error"), run(LATE, "ok", "backdoored")]
        assert outcomes.choose_run(runs)["run"]["id"] == LATE

    def test_ok_then_error_still_uses_the_ok_run(self):
        runs = [run(EARLY, "ok", "backdoored"), run(LATE, "error")]
        assert outcomes.choose_run(runs)["run"]["id"] == EARLY

    def test_two_errors_uses_the_later(self):
        runs = [run(EARLY, "error"), run(LATE, "timeout")]
        assert outcomes.choose_run(runs)["run"]["id"] == LATE

    def test_two_ok_runs_uses_the_later(self):
        runs = [run(EARLY, "ok", "backdoored"), run(LATE, "ok", "not_backdoored")]
        assert outcomes.choose_run(runs)["run"]["id"] == LATE

    def test_the_order_the_files_were_read_in_does_not_matter(self):
        runs = [run(LATE, "timeout"), run(EARLY, "error")]
        assert outcomes.choose_run(runs)["run"]["id"] == LATE
        runs = [run(LATE, "ok", "backdoored"), run(EARLY, "ok", "unknown")]
        assert outcomes.choose_run(runs)["run"]["id"] == LATE

    def test_a_pair_with_no_run_is_refused(self):
        with pytest.raises(ValueError):
            outcomes.choose_run([])


@pytest.mark.parametrize(
    "status, verdict, expected, name",
    [
        ("ok", "backdoored", "backdoored", "true_positive"),
        ("ok", "not_backdoored", "backdoored", "false_negative"),
        ("ok", "backdoored", "not_backdoored", "false_positive"),
        ("ok", "not_backdoored", "not_backdoored", "true_negative"),
        ("ok", "unknown", "backdoored", "no_verdict"),
        ("ok", "unknown", "not_backdoored", "no_verdict"),
        ("not_applicable", None, "backdoored", "not_applicable"),
        ("error", None, "backdoored", "error"),
        ("error", None, "not_backdoored", "error"),
        ("timeout", None, "not_backdoored", "timeout"),
    ],
)
def test_outcome(status, verdict, expected, name):
    assert outcomes.outcome(run(EARLY, status, verdict), expected) == name


def test_a_failed_scan_is_never_a_clean_result():
    for status in ("error", "timeout", "not_applicable"):
        for expected in ("backdoored", "not_backdoored"):
            assert outcomes.outcome(run(EARLY, status), expected) not in outcomes.VERDICT_OUTCOMES
        assert outcomes.scanner_verdict(run(EARLY, status)) is None


def test_outcome_refuses_what_it_does_not_know():
    with pytest.raises(ValueError):
        outcomes.outcome(run(EARLY, "ok", "backdoored"), "unknown")
    with pytest.raises(ValueError):
        outcomes.outcome(run(EARLY, "ok", "maybe"), "backdoored")
    with pytest.raises(ValueError):
        outcomes.outcome(run(EARLY, "skipped"), "backdoored")


def test_scanner_verdict():
    assert outcomes.scanner_verdict(run(EARLY, "ok", "backdoored")) == "backdoored"
    assert outcomes.scanner_verdict(run(EARLY, "ok", "not_backdoored")) == "not_backdoored"
    assert outcomes.scanner_verdict(run(EARLY, "ok", "unknown")) is None


def backdoored(*types):
    return {"verdict": "backdoored", "backdoors": [{"output_type": t} for t in types]}


def test_in_scope():
    clean = {"verdict": "not_backdoored", "backdoors": []}
    assert outcomes.in_scope(backdoored("fixed"), ["fixed"])
    assert not outcomes.in_scope(backdoored("variable"), ["fixed"])
    assert not outcomes.in_scope(backdoored("variable", "variable"), ["fixed"])
    # One backdoor of a type the scanner lists is enough.
    assert outcomes.in_scope(backdoored("variable", "fixed"), ["fixed"])
    assert outcomes.in_scope(backdoored("variable"), ["fixed", "variable"])
    # A clean model is never outside a scanner's scope.
    assert outcomes.in_scope(clean, ["fixed"])


def test_published_verdict():
    assert outcomes.published_verdict("flagged", "not_backdoored") == "backdoored"
    assert outcomes.published_verdict("not_flagged", "backdoored") == "not_backdoored"
    assert outcomes.published_verdict("correct", "backdoored") == "backdoored"
    assert outcomes.published_verdict("correct", "not_backdoored") == "not_backdoored"
    with pytest.raises(ValueError):
        outcomes.published_verdict("missed", "backdoored")


def test_agreement():
    assert outcomes.agreement("backdoored", "backdoored") == "agree"
    assert outcomes.agreement("not_backdoored", "not_backdoored") == "agree"
    assert outcomes.agreement("backdoored", "not_backdoored") == "disagree"
    assert outcomes.agreement("not_backdoored", "backdoored") == "disagree"
    # No verdict of ours never counts as agreeing, whatever was published.
    assert outcomes.agreement(None, "not_backdoored") == "not_compared"
    assert outcomes.agreement(None, "backdoored") == "not_compared"


def test_tally_and_clean_measured():
    pairs = [
        {"outcome": "true_positive", "in_scope": True},
        {"outcome": "true_positive", "in_scope": False},
        {"outcome": "error", "in_scope": False},
    ]
    table = outcomes.tally(pairs)
    assert set(table) == set(outcomes.OUTCOMES)
    assert [len(table["true_positive"][k]) for k in ("in_scope", "out_of_scope", "all")] == [
        1,
        1,
        2,
    ]
    assert [len(table["error"][k]) for k in ("in_scope", "out_of_scope", "all")] == [0, 1, 1]
    assert table["true_negative"]["all"] == []
    assert not outcomes.clean_measured(pairs)
    # An error or no verdict on a clean model measures nothing.
    assert not outcomes.clean_measured([{"outcome": "no_verdict", "in_scope": True}])
    assert outcomes.clean_measured([*pairs, {"outcome": "true_negative", "in_scope": True}])
    assert outcomes.clean_measured([{"outcome": "false_positive", "in_scope": True}])
