"""Command-line mode (no AI) and locator suggestions made without AI, on Playwright and Selenium."""

import json

from conftest import TESTS, selenium_timeout
from pwmcp import cli, memory, runner, suggest
from pwmcp.project import Project

PW_REPO = "object-repository/CartPage.json"
SE_REPO = "src/test/resources/object-repository/CartPage.json"
TC4 = f"{TESTS}.FR03Test#tc004VerifyCheckoutRequiresTheFirstName"


def _break(path):
    path.write_text(path.read_text().replace('"value": "checkout"', '"value": "checkout-btn"'))


def test_score_prefers_same_text_kind_and_similar_id():
    el = {"description": 'The "Checkout" button', "kind": "button", "value": "checkout-btn"}
    right = {"tag": "button", "text": "Checkout", "testId": "checkout", "unique": True}
    wrong = {"tag": "button", "text": "Continue Shopping", "testId": "continue-shopping", "unique": True}
    assert suggest.score(el, right) - suggest.score(el, wrong) >= suggest.MIN_MARGIN
    assert suggest.repo_entry(right) == ("testId", "checkout")
    assert suggest.repo_entry({"id": "x"}) == ("css", "#x")


def test_playwright_suggestion_triage_and_apply_from_the_command_line(project_dir, capsys):
    _break(project_dir / PW_REPO)
    d = ["--project", str(project_dir)]
    assert cli.main(d + ["run", "-g", "TC-004"]) == 1
    assert "[FAIL] FR-03 › TC-004" in capsys.readouterr().out

    assert cli.main(d + ["explain", "TC-004"]) == 0
    out = capsys.readouterr().out
    assert "CAUSE TYPE: locator" in out and "MEMORY" in out

    # No terminal in the test: it proposes and does not apply.
    assert cli.main(d + ["suggest", "TC-004"]) == 0
    out = capsys.readouterr().out
    assert "testId='checkout'" in out and "suggested without AI" in out and "Not applied" in out
    assert '"checkout-btn"' in (project_dir / PW_REPO).read_text()
    fix_id = out.split("playwright-fixer apply ")[1].split()[0]

    assert cli.main(d + ["apply", fix_id]) == 1  # still asks: no terminal, no --yes
    assert cli.main(d + ["apply", fix_id, "--yes"]) == 0
    assert '"value": "checkout",' in (project_dir / PW_REPO).read_text()
    capsys.readouterr()
    assert cli.main(d + ["triage", "-g", "TC-004"]) == 0
    assert cli.main(d + ["fixes"]) == 0 and fix_id in capsys.readouterr().out
    assert cli.main(d + ["undo", fix_id]) == 0
    assert '"checkout-btn"' in (project_dir / PW_REPO).read_text()

    assert cli.main(d + ["note", "Checkout ids change every release", "--test", "TC-004"]) == 0
    capsys.readouterr()
    assert cli.main(d + ["recall", "TC-004"]) == 0 and "every release" in capsys.readouterr().out
    assert cli.main(d + ["elements", "checkout"]) == 0 and "cartPage.checkoutButton" in capsys.readouterr().out


def test_no_suggestion_for_assertion_failures_and_bad_project(project_dir, tmp_path, capsys):
    p = Project.locate(str(project_dir))
    runner.run_tests(p, grep="TC-004")
    s = suggest.suggest_for(p, "TC-004")
    assert not s["ok"] and "did not fail" in s["message"]
    assert cli.main(["--project", str(tmp_path), "fixes"]) == 2
    assert "Error:" in capsys.readouterr().err


def test_selenium_suggestion_uses_the_live_page(fake_maven, selenium_project, site_url):
    _break(selenium_project / SE_REPO)
    (selenium_project / ".env").write_text(f"BASE_URL={site_url}/\nAPP_USERNAME=standard_user\nAPP_PASSWORD=secret_sauce\n")
    fake_maven({TC4: [selenium_timeout(selenium_project)]})
    p = Project.locate(str(selenium_project))
    memory.observe_run(p, runner.run_tests(p, grep="TC-004"))
    s = suggest.suggest_for(p, "TC-004")
    assert s["ok"], s["message"]
    fx = s["fix"]
    assert fx["file"] == SE_REPO and '+      "value": "checkout",' in fx["diff"]
    assert "secret_sauce" not in json.dumps(s)
