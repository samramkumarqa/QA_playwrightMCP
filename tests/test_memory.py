"""The fixer's memory: fixes and whether they held, flaky history, notes, and what a failure is shown."""

from pwmcp import fixes, memory
from pwmcp.project import Project
from pwmcp.runner import TestOutcome

REPO = "object-repository/CartPage.json"


def _outcome(title, status):
    return TestOutcome(title=title, file="tests/FR-03.spec.js", line=7, status=status)


def test_fixes_are_remembered_with_their_result(bare_project):
    p = Project.locate(str(bare_project))
    memory.remember_diagnosis(p, "FR-03 › TC-004: Checkout", "locator", "cartPage.checkoutButton", "waiting for …")
    fx = fixes.propose_fix(p, REPO, '"value": "checkout"', '"value": "checkout-now"', "Renamed test id")
    fixes.apply_fix(p, fx["id"])
    data = memory.load(p)["fixes"][0]
    assert data["test_key"] == "TC-004" and data["category"] == "locator" and data["status"] == "applied"

    memory.observe_run(p, [_outcome("FR-03 › TC-004: Checkout", "failed")])
    assert "did NOT make the test pass" in memory.recall(p, "TC-004")
    fixes.undo_fix(p, fx["id"])
    assert "was UNDONE" in memory.recall(p, "checkout")

    fx2 = fixes.propose_fix(p, REPO, '"value": "checkout"', '"value": "checkout-2"', "Second try", test="TC-004")
    fixes.apply_fix(p, fx2["id"])
    memory.observe_run(p, [_outcome("FR-03 › TC-004: Checkout (renamed)", "passed")])  # matched by TC id
    assert "(worked): Second try" in memory.recall(p, "TC-004")


def test_related_finds_same_test_same_element_and_notes(bare_project):
    p = Project.locate(str(bare_project))
    fx = fixes.propose_fix(p, REPO, '"value": "checkout"', '"value": "checkout-now"', "Renamed", test="TC-004")
    fixes.apply_fix(p, fx["id"])
    memory.record_flaky(p, "FR-09 › TC-020: Slow search", passed=1, runs=2)
    memory.record_flaky(p, "FR-09 › TC-020: Slow search", passed=2, runs=2)
    memory.add_note(p, "Search is slow on the QA server after 6 pm", test="TC-020")

    # Another test failing on the same element sees the earlier fix.
    other = memory.related(p, "FR-07 › TC-015: Pay", files=[REPO], values=["checkout-now"])
    assert other and other[0].startswith("[same element]")
    flaky = memory.related(p, "FR-09 › TC-020: Slow search")
    assert flaky[0].startswith("[flaky] FR-09 › TC-020: Slow search has been flaky 2 time(s)")
    assert flaky[1].startswith("[note N1") and "after 6 pm" in flaky[1]
    assert memory.related(p, "FR-01 › TC-001: Login") == []
    assert memory.recall(p, "nothing-like-this") == "Nothing in memory about 'nothing-like-this'."
    assert memory.flaky_count(p, "TC-020") == 2
