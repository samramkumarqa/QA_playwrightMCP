"""MCP server: lets the AI in your IDE run Playwright or Selenium tests, triage and diagnose failures
and fix the code, writing a change only after you approve it. It remembers earlier fixes and flaky tests.

Run with:  python -m pwmcp.server        (stdio; the IDE starts it)
Project:   PW_PROJECT_DIR=/path/to/project  (Playwright or Selenium Maven; or start it in that folder)
"""

from __future__ import annotations

import asyncio

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import fixes, inspector, memory, runner, service, suggest, triage
from .project import Project, ProjectError

INSTRUCTIONS = """\
Tools for a Page Object Model test project, either:
- Playwright (JavaScript): tests/*.spec.js, pages/*.js, locators in object-repository/<Page>.json,
  test data in test-data/TestData.xlsx; or
- Selenium (Java + TestNG + Maven): tests in src/test/java/.../tests/*Test.java, page classes with
  element constants (CartPage.CHECKOUT_BUTTON), locators in src/test/resources/object-repository/<Page>.json,
  test data in src/test/resources/test-data/TestData.xlsx.
Every result says which kind the project is.

When several tests fail, or the user asks what is wrong with the suite: call triage_failures first. It
re-runs failures to separate FLAKY tests (pass on a re-run: missing waits, shared data, slow app; don't
"fix" a locator for those) from REAL failures, and groups real failures by root cause. Fix group by group:
setup first (the user fixes the machine/.env, not the code), then shared locators (one fix, many tests).

To fix a failing test:
1. run_tests (one spec file or a filter like "TC-004"), then get_failure_details for the failing test.
   Read its MEMORY section first: an earlier fix for the same test or element tells you what worked
   before; a fix that was undone or didn't work tells you what not to try again.
2. Find the root cause. For an out-of-date locator, try suggest_locator_fix first. Use inspect_page to see the real locators on a page and find_elements to
   reuse existing page objects. Prefer fixing a wrong locator in the object repository JSON (one
   place) over editing tests. An assertion that sees a different value may be an app defect: say so
   and ask before changing expected values.
3. propose_fix with the smallest change, passing the test it is for. It does NOT write anything: show
   the user the diff and the reason, and ask whether to apply it.
4. Call apply_fix ONLY after the user explicitly says yes to that fix. Never apply a fix the user has
   not approved. Then run_tests again to confirm, and offer undo_fix if it made things worse.
Fixes are remembered automatically. Use remember only when the user asks you to keep a note.
Never read or print the .env file or credentials.
"""

mcp = MCPServer(name="playwright-fixer", title="Playwright Test Fixer", instructions=INSTRUCTIONS, version="2.1.0")

READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)


def _project(project_dir: str) -> Project:
    try:
        return Project.locate(project_dir)
    except ProjectError as e:
        raise ToolError(str(e)) from e


async def _call(fn, *args, **kw):
    """Run blocking work in a thread; turn user-fixable problems into readable tool errors."""
    try:
        return await asyncio.to_thread(fn, *args, **kw)
    except ProjectError as e:
        raise ToolError(str(e)) from e


# ------------------------------------------------------------- tests

@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
async def run_tests(spec: str = "", grep: str = "", project_dir: str = "") -> str:
    """Run the tests (Playwright with npx, Selenium with Maven) and summarize the result.

    spec: one test file, e.g. "tests/FR-01.spec.js" or "src/test/java/com/automation/tests/FR01Test.java"
    (empty = all). grep: only tests whose title/description matches, e.g. "TC-004".
    Returns pass/fail per test with the first line of each error.
    """
    p = _project(project_dir)

    def work():
        outcomes = runner.run_tests(p, spec, grep)
        memory.observe_run(p, outcomes)
        return f"{p.label} project.\n" + runner.summarize(outcomes)

    return await _call(work)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
async def triage_failures(spec: str = "", grep: str = "", reruns: int = 2, project_dir: str = "") -> str:
    """Run the tests, re-run each failure `reruns` times (1-5) to separate FLAKY tests from REAL
    failures, and group the real failures by root cause: setup, out-of-date locator (one element can
    fail many tests), wrong page, different value (test data or app defect), code error, timeout.
    Includes what memory knows about each group. Use it first when several tests fail.
    """
    p = _project(project_dir)

    def work():
        return triage.report(p, triage.triage(p, spec, grep, reruns))

    return await _call(work)


@mcp.tool(annotations=READ)
async def get_failure_details(test: str = "", project_dir: str = "") -> str:
    """Why a test failed in the last run: error, the failing spec lines, the page-object locators on
    those lines, the page's accessibility snapshot at the moment of failure, and hints.

    test: part of the test title (e.g. "TC-004") or "file:line"; empty = first failing test.
    """
    p = _project(project_dir)
    return await _call(service.explain, p, test)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
async def inspect_page(url_path: str = "/", login: bool = True, project_dir: str = "") -> str:
    """Open a page of the app in a headless browser (logging in first with the project's LoginPage
    and .env) and list its elements with working locators and whether each is unique. For Selenium
    projects the locators are shown as object-repository entries (strategy + value).

    url_path: path relative to BASE_URL, e.g. "/cart.html".
    """
    p = _project(project_dir)
    return await _call(inspector.inspect_page, p, url_path, login)


# ------------------------------------------------------------- reading the project

@mcp.tool(annotations=READ)
async def find_elements(query: str, page: str = "", project_dir: str = "") -> str:
    """Search the object repository for existing page-object elements, e.g. "cart button" ->
    commonPage.shoppingCartLink (Playwright) or CommonPage.SHOPPING_CART_LINK (Selenium). Use these
    instead of writing raw locators in tests."""
    p = _project(project_dir)
    hits = await _call(p.find_elements, query, page)
    if not hits:
        return f"No element matches {query!r}. Use inspect_page to see the live page."
    return "\n".join(
        f"- {h['use']}: {h.get('strategy')}={h.get('value')!r} ({h.get('kind')}, {h.get('description', '')}) [{h['file']}]"
        for h in hits
    )


@mcp.tool(annotations=READ)
async def read_file(path: str, start_line: int = 1, end_line: int = 0, project_dir: str = "") -> str:
    """Read a project file with line numbers (tests, pages, object-repository JSON, config).
    Leave out the line numbers when copying text into propose_fix."""
    p = _project(project_dir)
    return await _call(p.read, path, start_line, end_line)


@mcp.tool(annotations=READ)
async def list_project_files(project_dir: str = "") -> str:
    """List the project's files (without node_modules, target, reports and .env)."""
    p = _project(project_dir)
    files = await _call(p.list_files)
    problems = p.setup_problems()
    return "\n".join([f"{p.label} project at {p.root}", ""] + files +
                     ([""] + [f"Setup: {x}" for x in problems] if problems else []))


# ------------------------------------------------------------- fixing (human in the loop)

@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
async def propose_fix(file: str, old_text: str, new_text: str, reason: str, test: str = "",
                      project_dir: str = "") -> str:
    """Prepare a code change WITHOUT writing it. Replaces old_text (copied exactly from the file,
    occurring once) with new_text. Checks JSON, JavaScript, Java and XML syntax. test: the test it
    fixes (e.g. "TC-004"), so the fix is remembered against it. Returns a fix id and a diff: show both
    to the user and ask for approval before calling apply_fix."""
    p = _project(project_dir)
    fx = await _call(fixes.propose_fix, p, file, old_text, new_text, reason, test)
    return (
        f"Proposed fix {fx['id']} for {fx['file']} (nothing written yet).\n"
        f"Reason: {fx['reason']}\n\n```diff\n{fx['diff']}```\n\n"
        f"Ask the user to approve. Only after they say yes, call apply_fix with fix_id=\"{fx['id']}\"."
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False,
                                      open_world_hint=False))
async def apply_fix(fix_id: str, project_dir: str = "") -> str:
    """Write a proposed fix to the file. ONLY call this after the user explicitly approved this
    fix id. The original is backed up (undo_fix restores it)."""
    p = _project(project_dir)
    fx = await _call(fixes.apply_fix, p, fix_id)
    return (f"Applied fix {fx['id']} to {fx['file']}. The IDE shows the change. "
            f"Run the test again to confirm; undo_fix(\"{fx['id']}\") reverts it.")


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False))
async def undo_fix(fix_id: str, project_dir: str = "") -> str:
    """Restore the file as it was before an applied fix."""
    p = _project(project_dir)
    fx = await _call(fixes.undo_fix, p, fix_id)
    return f"Undid fix {fx['id']}: {fx['file']} is back to its previous content."


@mcp.tool(annotations=READ)
async def list_fixes(project_dir: str = "") -> str:
    """Fixes proposed in this project and their status (pending / applied / undone)."""
    p = _project(project_dir)
    items = await _call(fixes.list_fixes, p)
    return "\n".join(f"- {f['id']} [{f['status']}] {f['file']}: {f['reason']}" for f in items) or "No fixes yet."


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
async def suggest_locator_fix(test: str = "", project_dir: str = "") -> str:
    """For a test that failed because a locator no longer matches: open the element's page and find
    the element that is clearly the same one today (same text/label, kind, similar test id, unique),
    then PROPOSE the object-repository change (nothing written). Fast and deterministic; use it before
    working out a locator fix yourself. Show the diff and ask before apply_fix."""
    p = _project(project_dir)

    def work():
        s = suggest.suggest_for(p, test)
        if not s.get("ok"):
            return s["message"]
        fx = s["fix"]
        return (f"Proposed fix {fx['id']} for {fx['file']} (nothing written yet).\nReason: {fx['reason']}\n\n"
                f"```diff\n{fx['diff']}```\n\nAsk the user to approve. Only after they say yes, call apply_fix "
                f"with fix_id=\"{fx['id']}\".")

    return await _call(work)


# ------------------------------------------------------------- memory

@mcp.tool(annotations=READ)
async def recall(query: str = "", project_dir: str = "") -> str:
    """Search the fixer's memory of this project: earlier fixes (and whether they worked), flaky tests,
    and notes. query: words such as a test id ("TC-004"), an element ("checkout"), or a file; empty =
    everything recent."""
    p = _project(project_dir)
    return await _call(memory.recall, p, query)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
async def remember(note: str, test: str = "", project_dir: str = "") -> str:
    """Keep a note about the project for future sessions, e.g. "TC-007 fails on Mondays: the delivery
    slots are closed". Only when the user asks you to remember something."""
    p = _project(project_dir)
    n = await _call(memory.add_note, p, note, test)
    return f"Noted ({n['id']}). It will show up with {test or 'matching tests'} from now on."


# ------------------------------------------------------------- prompts (slash commands in the IDE)

@mcp.prompt(title="Triage the test suite")
def triage_suite() -> str:
    """Run everything, separate flaky from real failures, group by cause, and plan the fixes."""
    return (
        "Triage my test suite with the playwright-fixer tools: call triage_failures. Then give me a short "
        "summary: how many passed, which tests are flaky (and what usually causes that), and the real "
        "failures grouped by cause, in the order to fix them. Don't change anything yet; ask me which group "
        "to fix first."
    )


@mcp.prompt(title="Fix a failing test")
def fix_failing_test(test: str = "") -> str:
    """Guided workflow: run, diagnose, propose a fix, apply after approval, re-run."""
    target = f'the test "{test}"' if test else "the failing tests"
    return (
        f"Fix {target} in my test project using the playwright-fixer tools. "
        f"First run_tests{' with grep=' + repr(test) if test else ''}, then get_failure_details. "
        "Explain the root cause in two or three sentences. If it's a code problem, propose_fix the smallest "
        "change (prefer the object repository JSON for locators) and show me the diff. Wait for my approval "
        "before apply_fix, then run the test again and tell me the result."
    )


def main() -> None:
    """No arguments: the MCP server (how an IDE starts it). With a command: the command-line mode."""
    import sys

    if len(sys.argv) > 1:
        from . import cli

        sys.exit(cli.main(sys.argv[1:]))
    mcp.run("stdio")


if __name__ == "__main__":
    main()
