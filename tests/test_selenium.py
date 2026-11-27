"""Selenium (Java + TestNG + Maven) projects: detection, running through Maven, Surefire parsing,
failure details, triage and Java fixes. Maven is replaced by tests/fake_mvn.py (real report format)."""

import json

import pytest

from conftest import TESTS, selenium_timeout
from pwmcp import fixes, memory, runner, triage
from pwmcp.project import Project, ProjectError

TC4 = f"{TESTS}.FR03Test#tc004VerifyCheckoutRequiresTheFirstName"
TC1 = f"{TESTS}.FR01Test#tc001VerifySuccessfulLoginWithValidCredentials"
TC5 = f"{TESTS}.FR04Test#tc005VerifyTheProductDetailsPageOpensFromThe"
REPO = "src/test/resources/object-repository/CartPage.json"


def _break_checkout(project_dir):
    repo = project_dir / REPO
    repo.write_text(repo.read_text().replace('"value": "checkout"', '"value": "checkout-btn"'))


def test_detects_selenium_maven_projects(selenium_project, tmp_path):
    p = Project.locate(str(selenium_project))
    assert p.kind == "selenium" and p.label == "Selenium (Java + TestNG)"
    assert p.repo_dir == selenium_project / "src/test/resources/object-repository"
    assert p.find_elements("checkout", page="Cart")[0]["use"] == "CartPage.CHECKOUT_BUTTON"
    assert p.element("CartPage", "CHECKOUT_BUTTON")["value"] == "checkout"
    assert p.element("cartPage", "checkoutButton")["file"] == REPO
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "pom.xml").write_text("<project><artifactId>no-ui</artifactId></project>")
    with pytest.raises(ProjectError, match="Selenium Maven project"):
        Project.locate(str(tmp_path / "plain"))
    with pytest.raises(ProjectError, match="off limits"):
        p.path("target/surefire-reports/x.xml", must_exist=False)


def test_runs_selected_tests_through_maven(fake_maven, selenium_project):
    calls = fake_maven({TC4: [selenium_timeout(selenium_project)],
                        f"{TESTS}.FR05Test#tc006VerifyTheUserCanLogOut": ["skip:Run = N in test-data/TestData.xlsx"]})
    p = Project.locate(str(selenium_project))
    outcomes = runner.run_tests(p)
    assert [o.status for o in outcomes] == ["passed", "passed", "passed", "failed", "passed", "skipped"]
    tc4 = outcomes[3]
    assert tc4.title == "FR03Test › TC-004: Verify checkout requires the first name"
    assert tc4.id.startswith("src/test/java/com/automation/tests/FR03Test.java:")
    assert tc4.error.startswith("TimeoutException: Expected condition failed: waiting for element to be clickable")
    assert tc4.screenshot == "target/screenshots/tc004VerifyCheckoutRequiresTheFirstName.png"
    assert "-Dtest=" not in calls.read_text()  # a full run runs the testng.xml suite

    runner.run_tests(p, grep="TC-004")
    last = json.loads(calls.read_text().splitlines()[-1])
    assert f"-Dtest={TESTS}.FR03Test#tc004VerifyCheckoutRequiresTheFirstName" in last
    runner.run_tests(p, spec="src/test/java/com/automation/tests/FR01Test.java")
    last = json.loads(calls.read_text().splitlines()[-1])
    assert f"-Dtest={TESTS}.FR01Test#tc001VerifySuccessfulLoginWithValidCredentials+tc002VerifyALockedOutUserCannotLogIn" in last
    with pytest.raises(ProjectError, match="No test matches"):
        runner.run_tests(p, grep="TC-999")


def test_failure_details_point_at_the_json_locator(fake_maven, selenium_project):
    _break_checkout(selenium_project)
    fake_maven({TC4: [selenium_timeout(selenium_project)]})
    p = Project.locate(str(selenium_project))
    runner.run_tests(p, grep="TC-004")
    o = runner.find_outcome(runner.last_outcomes(p), "TC-004")
    text = runner.failure_details(p, o)
    assert ">>" in text and "cartPage.click(CartPage.CHECKOUT_BUTTON);" in text
    assert f"- CartPage.CHECKOUT_BUTTON -> testId='checkout-btn'  [{REPO}]" in text
    assert "ALSO IN THE STACK: src/test/java/com/automation/pages/BasePage.java" in text
    assert ("Selenium never found cssSelector [data-test=\"checkout-btn\"]. It is CartPage.CHECKOUT_BUTTON "
            f"(testId='checkout-btn') in {REPO}.") in text
    assert "Screenshot of the browser when it failed: target/screenshots/" in text
    assert triage.classify(p, o) == ("locator", f"CartPage.CHECKOUT_BUTTON (testId='checkout-btn') in {REPO}")


def test_assertion_and_setup_failures_are_told_apart(fake_maven, selenium_project):
    t = "src/test/java/com/automation/tests/FR01Test.java"
    assertion = {"type": "java.lang.AssertionError", "message": "Products title expected [Products] but found [Items]",
                 "trace": f"java.lang.AssertionError: Products title expected [Products] but found [Items]\n"
                          f"\tat org.testng.Assert.fail(Assert.java:110)\n"
                          f"\tat {TESTS}.FR01Test.tc001VerifySuccessfulLoginWithValidCredentials(FR01Test.java:30)\n"}
    login = {"type": "java.lang.IllegalStateException",
             "message": "No login credentials: copy .env.example to .env and set APP_USERNAME and APP_PASSWORD",
             "trace": "java.lang.IllegalStateException: No login credentials\n"
                      "\tat com.automation.pages.LoginPage.login(LoginPage.java:37)\n"}
    fake_maven({TC1: [assertion], TC5: [login]})
    p = Project.locate(str(selenium_project))
    outcomes = {o.title.split(":")[0].split("› ")[1]: o for o in runner.run_tests(p)}
    tc1, tc5 = outcomes["TC-001"], outcomes["TC-005"]
    assert triage.classify(p, tc1)[0] == "assertion"
    assert "expected [Products] but the app showed [Items]" in runner.failure_details(p, tc1)
    assert tc1.error_file == t
    assert triage.classify(p, tc5)[0] == "setup"
    assert "Project setup problem, not a test bug" in runner.failure_details(p, tc5)


def test_compile_errors_and_missing_maven_are_explained(fake_maven, selenium_project, monkeypatch):
    fake_maven(compile_error="/x/src/test/java/com/automation/tests/FR03Test.java:[37,25] cannot find symbol")
    p = Project.locate(str(selenium_project))
    with pytest.raises(ProjectError, match=r"doesn't compile[\s\S]*FR03Test.java:\[37,25\] cannot find symbol"):
        runner.run_tests(p)
    monkeypatch.setenv("PATH", "/nonexistent")
    with pytest.raises(ProjectError, match="Maven isn't installed"):
        runner.run_tests(p)


def test_triage_separates_flaky_from_real_and_remembers(fake_maven, selenium_project):
    _break_checkout(selenium_project)
    flaky = selenium_timeout(selenium_project, "inventory-item-name")  # fails once, then passes
    fake_maven({TC4: [selenium_timeout(selenium_project)], TC5: [flaky, "pass"]})
    p = Project.locate(str(selenium_project))
    res = triage.triage(p, reruns=2)
    assert [o.title.split(":")[0] for o, _, _ in res.flaky] == ["FR04Test › TC-005"]
    assert [(o.title.split(":")[0], c) for o, c, _ in res.failing] == [("FR03Test › TC-004", "locator")]
    text = triage.report(p, res)
    assert "TRIAGE of 6 Selenium (Java + TestNG) tests: 4 passed, 1 failing every time, 1 flaky, 0 skipped." in text
    assert "1. [locator] Element not found: a locator is out of date" in text
    assert f"cause: CartPage.CHECKOUT_BUTTON (testId='checkout-btn') in {REPO}" in text
    assert "FR04Test › TC-005: Verify the product details page opens from the" in text and "passed 2 of 2 re-runs" in text
    assert (selenium_project / ".pwmcp" / "triage-report.md").exists()
    assert memory.flaky_count(p, "TC-005") == 1
    # The last run stays the first full run, so get_failure_details still sees every failure.
    assert sum(o.failed for o in runner.last_outcomes(p)) == 2


def test_java_fixes_are_syntax_checked_and_remembered(fake_maven, selenium_project):
    p = Project.locate(str(selenium_project))
    t = "src/test/java/com/automation/tests/FR03Test.java"
    with pytest.raises(ProjectError, match="break the Java syntax"):
        fixes.propose_fix(p, t, "cartPage.click(CartPage.CHECKOUT_BUTTON);", "cartPage.click(CartPage.CHECKOUT_BUTTON;", "r")
    fx = fixes.propose_fix(p, t, "        cartPage.click(CartPage.CHECKOUT_BUTTON);",
                           "        cartPage.waitForPage();\n        cartPage.click(CartPage.CHECKOUT_BUTTON);",
                           "Wait for the cart first", test="TC-004")
    fixes.apply_fix(p, fx["id"])
    assert "cartPage.waitForPage();\n        cartPage.click" in (selenium_project / t).read_text()
    assert "for FR03Test" not in memory.recall(p, "TC-004") and "for TC-004" in memory.recall(p, "TC-004")
    fake_maven()
    runner.run_tests(p, grep="TC-004")
    memory.observe_run(p, runner.last_outcomes(p))
    assert "(worked)" in memory.recall(p, "TC-004")


def test_inspect_page_logs_in_and_lists_repository_locators(selenium_project, site_url):
    from pwmcp import inspector

    (selenium_project / ".env").write_text(f"BASE_URL={site_url}/\nAPP_USERNAME=standard_user\nAPP_PASSWORD=secret_sauce\n")
    p = Project.locate(str(selenium_project))
    text = inspector.inspect_page(p, "/cart.html")
    assert "Logged in first: yes · test id attribute: data-test" in text
    assert "Put a locator in the object repository JSON as shown" in text
    assert '- "strategy": "testId", "value": "checkout"  [button, unique]  Checkout' in text
    assert "secret_sauce" not in text  # credentials never reach the AI
