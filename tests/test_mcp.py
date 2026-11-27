"""End to end over real MCP (stdio), the way IntelliJ's AI plugin talks to the server:
a test fails because of a wrong locator -> diagnose -> inspect the page -> propose -> apply -> green."""

import asyncio
import os
import sys

from conftest import ROOT, needs_node
from mcp import Client
from mcp.client.stdio import StdioServerParameters


def _server(project_dir):
    return StdioServerParameters(command=sys.executable, args=["-m", "pwmcp.server"], cwd=str(ROOT),
                                 env={"PW_PROJECT_DIR": str(project_dir),
                                      **{k: v for k, v in os.environ.items() if k.startswith("PLAYWRIGHT_")}})


def _text(result) -> str:
    return "\n".join(getattr(c, "text", "") for c in result.content)


async def _call(client, name, **args):
    r = await client.call_tool(name, args, read_timeout_seconds=600)
    return r.is_error if hasattr(r, "is_error") else r.isError, _text(r)


def test_server_lists_tools_and_prompt(bare_project):
    async def go():
        async with Client(_server(bare_project)) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            prompts = [p.name for p in (await c.list_prompts()).prompts]
            err, text = await _call(c, "run_tests")  # downloaded project: not installed, no .env
            return tools, prompts, err, text

    tools, prompts, err, text = asyncio.run(go())
    assert set(tools) == {"run_tests", "triage_failures", "get_failure_details", "inspect_page", "find_elements",
                          "read_file", "list_project_files", "propose_fix", "apply_fix", "undo_fix", "list_fixes",
                          "recall", "remember", "suggest_locator_fix"}
    assert tools["apply_fix"].annotations.destructive_hint is True
    assert tools["get_failure_details"].annotations.read_only_hint is True
    assert sorted(prompts) == ["fix_failing_test", "triage_suite"]
    assert err and "npm install" in text and "cp .env.example .env" in text


@needs_node
def test_fix_a_broken_locator_end_to_end(project_dir):
    repo = project_dir / "object-repository" / "CartPage.json"
    repo.write_text(repo.read_text().replace('"value": "checkout"', '"value": "checkout-btn"'))

    async def go():
        log = {}
        async with Client(_server(project_dir)) as c:
            log["run1"] = await _call(c, "run_tests", grep="TC-004")
            log["details"] = await _call(c, "get_failure_details", test="TC-004")
            log["inspect"] = await _call(c, "inspect_page", url_path="/cart.html")
            log["found"] = await _call(c, "find_elements", query="checkout button")
            log["propose"] = await _call(
                c, "propose_fix", file="object-repository/CartPage.json",
                old_text='"value": "checkout-btn"', new_text='"value": "checkout"',
                reason="The Checkout button's test id is 'checkout', not 'checkout-btn'.")
            log["untouched"] = repo.read_text()
            fix_id = log["propose"][1].split("Proposed fix ")[1].split()[0]
            log["apply"] = await _call(c, "apply_fix", fix_id=fix_id)
            log["applied"] = repo.read_text()
            log["run2"] = await _call(c, "run_tests", grep="TC-004")
            log["fixes"] = await _call(c, "list_fixes")
            log["recall"] = await _call(c, "recall", query="TC-004")
            # The same locator breaks again later: the failure details now show what worked last time.
            repo.write_text(repo.read_text().replace('"value": "checkout"', '"value": "checkout-btn"'))
            await _call(c, "run_tests", grep="TC-004")
            log["details2"] = await _call(c, "get_failure_details", test="TC-004")
        return log

    log = asyncio.run(go())
    err, run1 = log["run1"]
    assert not err and "[FAIL] FR-03 › TC-004" in run1
    details = log["details"][1]
    assert "waiting for getByTestId('checkout-btn')" in details
    assert "cartPage.checkoutButton -> getByTestId('checkout-btn')  [object-repository/CartPage.json]" in details
    assert 'button "Checkout"' in details  # page snapshot at the moment of failure
    assert "getByTestId('checkout')  [button, unique]  Checkout" in log["inspect"][1]
    assert "cartPage.checkoutButton" in log["found"][1]
    assert '-      "value": "checkout-btn",' in log["propose"][1] and "nothing written yet" in log["propose"][1]
    assert '"checkout-btn"' in log["untouched"]  # proposing never writes
    assert not log["apply"][0]
    assert '"value": "checkout"' in log["applied"]
    assert "1 passed" in log["run2"][1]
    assert "[applied]" in log["fixes"][1]
    assert "CAUSE TYPE: locator" in details and "nothing recorded for this test or element yet" in details
    recall = log["recall"][1]
    assert "for FR-03 › TC-004: Verify checkout requires the first name in object-repository/CartPage.json (worked)" in recall
    assert "MEMORY (earlier fixes, flaky history, notes):\n- [same test]" in log["details2"][1]
    assert "(worked): The Checkout button's test id is 'checkout'" in log["details2"][1]


@needs_node
def test_triage_groups_a_shared_locator_and_spots_a_flaky_test(project_dir):
    repo = project_dir / "object-repository" / "CartPage.json"
    repo.write_text(repo.read_text().replace('"value": "checkout"', '"value": "checkout-btn"'))
    # A second test that clicks the same Checkout button, so one broken locator fails two tests.
    spec = (project_dir / "tests" / "FR-03.spec.js").read_text()
    (project_dir / "tests" / "FR-03b.spec.js").write_text(
        spec.replace("TC-004: Verify checkout requires the first name", "TC-099: Checkout opens the details form")
            .replace('"FR-03"', '"FR-03b"').replace('shouldRun("TC-004")', 'shouldRun("TC-004")'))
    # A flaky test: fails on its first run only.
    (project_dir / "tests" / "FLAKY.spec.js").write_text("""
const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');
test('TC-090: Flaky counter', async () => {
  const f = path.join(__dirname, '..', '.flaky-count');
  const n = fs.existsSync(f) ? Number(fs.readFileSync(f, 'utf8')) : 0;
  fs.writeFileSync(f, String(n + 1));
  expect(n, 'fails on the first run only').toBeGreaterThan(0);
});
""")

    async def go():
        async with Client(_server(project_dir)) as c:
            triage = await _call(c, "triage_failures", reruns=1)
            note = await _call(c, "remember", note="TC-090 depends on a counter file; it always fails on a clean run",
                               test="TC-090")
            recall = await _call(c, "recall", query="TC-090")
            details = await _call(c, "get_failure_details", test="TC-090")
            return triage, note, recall, details

    (err, text), note, recall, details = asyncio.run(go())
    assert not err, text
    assert "Playwright (JavaScript) tests:" in text and "2 failing every time, 1 flaky" in text
    assert ("cause: cartPage.checkoutButton (testId='checkout-btn') in object-repository/CartPage.json"
            "  -> one root cause, 2 tests") in text
    assert "TC-004" in text and "TC-099" in text
    assert "FLAKY.spec.js" in text and "passed 1 of 1 re-runs" in text
    assert "Noted (N1)" in note[1]
    assert "TC-090: Flaky counter: flaky 1 time(s)" in recall[1] and "depends on a counter file" in recall[1]
    assert "[flaky] TC-090: Flaky counter has been flaky 1 time(s)" in details[1]
    assert "[note N1" in details[1]
