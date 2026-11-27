import functools
import http.server
import os
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIXTURE = ROOT / "tests" / "fixtures" / "shop-project"
NODE = shutil.which("npm") is not None
needs_node = pytest.mark.skipif(not NODE, reason="node/npm not installed")


@pytest.fixture(scope="session")
def site_url():
    """Serve tests/site (a small practice shop) on a free local port."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "tests" / "site"))
    handler.log_message = lambda *a, **k: None
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


@pytest.fixture(scope="session")
def installed_modules(tmp_path_factory):
    """npm install the fixture project once; tests copy node_modules from here."""
    if not NODE:
        pytest.skip("npm not installed")
    d = tmp_path_factory.mktemp("npm")
    shutil.copy(FIXTURE / "package.json", d / "package.json")
    run = lambda c: subprocess.run(c, cwd=d, shell=True, capture_output=True, text=True, timeout=600)
    r = run("npm install --silent --no-audit --no-fund")
    assert r.returncode == 0, r.stderr
    pin = os.getenv("PW_TEST_VERSION")  # match the browser build installed on this machine
    if pin:
        assert run(f"npm install --silent --no-audit --no-fund -D @playwright/test@{pin}").returncode == 0
    return d / "node_modules"


@pytest.fixture
def bare_project(tmp_path):
    """The generated project exactly as downloaded: no node_modules, no .env."""
    dst = tmp_path / "shop-project"
    shutil.copytree(FIXTURE, dst)
    return dst


@pytest.fixture
def project_dir(bare_project, installed_modules, site_url):
    """Ready to run: dependencies linked and .env written for the practice shop."""
    (bare_project / "node_modules").symlink_to(installed_modules, target_is_directory=True)
    (bare_project / ".env").write_text(f"BASE_URL={site_url}/\nAPP_USERNAME=standard_user\nAPP_PASSWORD=secret_sauce\n")
    return bare_project


# ------------------------------------------------------------- Selenium (Java + TestNG + Maven)

SELENIUM_FIXTURE = ROOT / "tests" / "fixtures" / "selenium-project"
TESTS = "com.automation.tests"
ALL_SELENIUM = [f"{TESTS}.FR01Test#tc001VerifySuccessfulLoginWithValidCredentials",
                f"{TESTS}.FR01Test#tc002VerifyALockedOutUserCannotLogIn",
                f"{TESTS}.FR02Test#tc003VerifyAddingTheBackpackToTheCartUpdates",
                f"{TESTS}.FR03Test#tc004VerifyCheckoutRequiresTheFirstName",
                f"{TESTS}.FR04Test#tc005VerifyTheProductDetailsPageOpensFromThe",
                f"{TESTS}.FR05Test#tc006VerifyTheUserCanLogOut"]


def java_line(project_dir, rel, needle):
    """Line number of the first line containing needle, for realistic stack traces."""
    for i, line in enumerate((project_dir / rel).read_text().splitlines(), 1):
        if needle in line:
            return i
    raise AssertionError(f"{needle!r} not in {rel}")


@pytest.fixture
def selenium_project(tmp_path):
    """The generated Selenium project with .env, and a fake `mvn` first on the PATH."""
    dst = tmp_path / "selenium-project"
    shutil.copytree(SELENIUM_FIXTURE, dst)
    (dst / ".env").write_text("BASE_URL=http://127.0.0.1:9/\nAPP_USERNAME=standard_user\nAPP_PASSWORD=secret_sauce\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    mvn = bin_dir / "mvn"
    mvn.write_text(f"#!/bin/sh\nexec {sys.executable} {ROOT / 'tests' / 'fake_mvn.py'} \"$@\"\n")
    mvn.chmod(0o755)
    return dst


@pytest.fixture
def fake_maven(selenium_project, tmp_path, monkeypatch):
    """Configure what the fake Maven reports: returns set(results=..., compile_error=...)."""
    scenario = tmp_path / "scenario.json"
    calls = tmp_path / "mvn-calls.log"

    def set_(results=None, compile_error=""):
        scenario.write_text(__import__("json").dumps(
            {"all": ALL_SELENIUM, "results": results or {}, "compile_error": compile_error, "calls": str(calls)}))
        return calls

    set_()
    monkeypatch.setenv("FAKE_MVN_SCENARIO", str(scenario))
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
    return set_


def selenium_timeout(project_dir, test_value="checkout-btn"):
    """The Surefire failure for TC-004 when the Checkout button's locator is wrong."""
    t = "src/test/java/com/automation/tests/FR03Test.java"
    b = "src/test/java/com/automation/pages/BasePage.java"
    msg = (f'Expected condition failed: waiting for element to be clickable: By.cssSelector: [data-test="{test_value}"] '
           "(tried for 10 second(s) with 500 milliseconds interval)")
    trace = (f"org.openqa.selenium.TimeoutException: {msg}\nBuild info: version: '4.52.0'\n"
             "\tat org.openqa.selenium.support.ui.WebDriverWait.timeoutException(WebDriverWait.java:84)\n"
             "\tat org.openqa.selenium.support.ui.FluentWait.until(FluentWait.java:228)\n"
             f"\tat com.automation.pages.BasePage.click(BasePage.java:{java_line(project_dir, b, 'public void click')+1})\n"
             f"\tat com.automation.tests.FR03Test.tc004VerifyCheckoutRequiresTheFirstName(FR03Test.java:"
             f"{java_line(project_dir, t, 'CartPage.CHECKOUT_BUTTON')})\n"
             "\tat java.base/jdk.internal.reflect.DirectMethodHandleAccessor.invoke(DirectMethodHandleAccessor.java:103)\n")
    return {"type": "org.openqa.selenium.TimeoutException", "message": msg, "trace": trace}
