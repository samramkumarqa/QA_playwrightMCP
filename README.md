# 🩺 Playwright Test Fixer: an MCP server for your IDE

When a test fails, ask the AI in **IntelliJ** (or VS Code) *"why is TC-004 failing?"*.
Through this [MCP](https://modelcontextprotocol.io) server the AI **runs the test**, reads the error, the
failing lines, the page-object locators and a **snapshot of the page at the moment of failure**, opens
the live page to see the **real locators**, and **proposes a fix as a diff**. Nothing is written until
**you approve it**; then the change lands in your files and the test is re-run.

Works with **Playwright (JavaScript)** and **Selenium (Java + TestNG + Maven)** Page Object Model projects,
as the AI Automation Code Generator makes them.

**New in 2.0**
- **Triage the whole suite**: every failure is re-run to separate **flaky** tests from **real** failures,
  and real failures are **grouped by root cause**. One broken locator that fails five tests shows up as one
  problem with one fix.
- **Memory**: every applied fix is remembered, with whether it worked, was undone, or didn't make the test
  pass. Flaky history and notes are remembered too. The AI sees the relevant part next to every failure,
  so a problem fixed last month is recognized straight away.
- **Selenium (Java) support**: runs tests through Maven, reads the Surefire reports and Java stack traces,
  maps `CartPage.CHECKOUT_BUTTON` to its locator in the JSON object repository, explains Selenium exceptions,
  checks Java syntax before a fix is proposed, and shows the screenshot BaseTest saves.

Works with any MCP-capable AI plugin (GitHub Copilot, Claude Code, JetBrains AI Assistant, DevoxxGenie)
and any model; set up here with **GitHub Copilot** in a JetBrains IDE.

> Part 3 of a QA AI toolkit:
> [AI Test Case Generator](https://github.com/samramkumarqa/GenerativeAI) (requirements → test cases) ·
> [AI Automation Code Generator](https://github.com/samramkumarqa/QA_generateAutomationcodes) (test cases → Playwright POM project) ·
> **Playwright Test Fixer** (keeps that project green, inside the IDE).

## What a session looks like

**Triage first** (`/triage_suite`):
```
You:  What's wrong with the suite?
AI:   → triage_failures(reruns=2)
      TRIAGE of 14 Selenium (Java + TestNG) tests: 10 passed, 3 failing every time, 1 flaky, 0 skipped.
      REAL FAILURES, grouped by cause:
      1. [locator] Element not found: a locator is out of date
         cause: CartPage.CHECKOUT_BUTTON (testId='checkout-btn') in …/CartPage.json  -> one root cause, 3 tests
         memory: [same element] 2026-10-14 fix 3f9a1c2e for TC-004 … (worked)
      FLAKY: FR04Test › TC-005 … passed 2 of 2 re-runs; flaky 3 times so far
AI:   Three tests share one broken locator; last time the fix was in CartPage.json. Fix that first?
```

**Then fix one**:

```
You:  TC-004 is failing, fix it.
AI:   → run_tests(grep="TC-004")          [FAIL] FR-03 › TC-004 … Test timeout of 30000ms exceeded.
      → get_failure_details("TC-004")     waiting for getByTestId('checkout-btn') · line 20
                                          cartPage.checkoutButton → object-repository/CartPage.json
                                          page snapshot: button "Checkout" is on the page
      → inspect_page("/cart.html")        getByTestId('checkout') [button, unique] Checkout
      → propose_fix(CartPage.json, "checkout-btn" → "checkout")
AI:   The Checkout button's test id is "checkout", but the object repository says "checkout-btn".
      Fix 3f9a1c2e (nothing written yet):
        -      "value": "checkout-btn",
        +      "value": "checkout",
      Apply it?
You:  yes
AI:   → apply_fix("3f9a1c2e")  → run_tests(grep="TC-004")   1 passed ✅
```

## Tools

| Tool | What it gives the AI |
|---|---|
| `run_tests(spec, grep)` | Runs the tests (`npx playwright test`, or `mvn test` for Selenium); pass/fail per test with the first error line. Reports setup problems (no `npm install`, no Maven/JDK, no `.env`, no browser, compile errors) in plain words. |
| `triage_failures(spec, grep, reruns)` | Runs the suite, re-runs every failure (1-5 times) to separate **flaky** from **real** failures, and groups real failures by cause: setup, out-of-date locator, wrong page, different value (test data or app defect), code error, timeout. Saves `.pwmcp/triage-report.md`. |
| `get_failure_details(test)` | Error and call log, the failing lines (marked), the **page-object elements on those lines with their locators and JSON file**, the **accessibility snapshot of the page when it failed** (Playwright) or the screenshot (Selenium), hints for common causes, the cause type, and **what memory knows** about this test or element. |
| `inspect_page(url_path)` | Opens the page in a headless browser (logging in with the project's own `LoginPage` and `.env`) and lists elements with working locators, and whether each is **unique** and **visible**. For Selenium projects the locators are shown as object-repository entries (`"strategy": "testId", "value": "checkout"`), ready for the JSON. |
| `find_elements(query)` | Searches the object repository (`"cart button"` → `commonPage.shoppingCartLink`) so fixes reuse page objects instead of raw locators. |
| `read_file`, `list_project_files` | Project files with line numbers. `.env`, `node_modules` and `.git` are off limits. |
| `suggest_locator_fix(test)` | For an out-of-date locator: opens the element's page, finds the element that is clearly the same one today (same text, kind, similar test id, unique) and **proposes** the object-repository change. No AI involved; it says so when no candidate is clearly best. |
| `propose_fix(file, old_text, new_text, reason, test)` | Prepares a change and returns a **diff + fix id**. **Writes nothing.** Rejects changes that would break JSON, JavaScript (`node --check`), Java (tree-sitter) or XML syntax. |
| `apply_fix(fix_id)` | Writes an approved fix, after checking the file hasn't changed since the proposal; keeps a backup. |
| `undo_fix(fix_id)`, `list_fixes()` | Restore the backup; see pending / applied / undone fixes. |
| `recall(query)` | Searches memory: earlier fixes and whether they held, flaky tests, notes. |
| `remember(note, test)` | Keeps a note for future sessions, when you ask (e.g. *"TC-007 fails on Mondays: no delivery slots"*). |
| Prompts **`/triage_suite`**, **`/fix_failing_test`** | Slash commands that run the guided workflows. |

### Human in the loop, enforced in three places
1. `propose_fix` can't write. Only `apply_fix` writes, and only a fix that was proposed, to a file that
   hasn't changed since (so it never overwrites your own edits). Every apply is backed up and undoable.
2. The server instructions tell the model to call `apply_fix` only after you say yes to that fix id.
3. `apply_fix` and `undo_fix` are marked *destructive*, so IDE plugins ask before running them (keep
   auto-approve off in Copilot so you confirm each tool call).

Credentials stay on your machine: the AI can't read `.env`, and `inspect_page` logs in inside a local
browser process.

## Setup (macOS) with IntelliJ / PyCharm + GitHub Copilot

**1. Install the server** (Python 3.10+):
```bash
cd ~/AI/QA_playwrightMCP
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
python -m playwright install chromium     # only needed for inspect_page on Selenium projects
```

**2. Have a project ready** (e.g. one generated by the AI Automation Code Generator).

Playwright:
```bash
cd ~/AI/playwright-pom-saucedemo-com
npm install
npx playwright install chromium
cp .env.example .env      # then fill in BASE_URL, APP_USERNAME, APP_PASSWORD
```
Selenium (needs a JDK 17+ and Maven; `brew install openjdk@17 maven`):
```bash
cd ~/AI/selenium-pom-saucedemo-com
cp .env.example .env      # then fill in BASE_URL, APP_USERNAME, APP_PASSWORD
mvn test-compile          # downloads the dependencies once
```
`PW_PROJECT_DIR` points at either kind; the server works out which it is.

**3. Install GitHub Copilot:** Settings → Plugins → Marketplace → **GitHub Copilot** → Install →
restart, then sign in with your GitHub account (Copilot icon in the toolbar).

**4. Add the server:** Settings → Tools → **GitHub Copilot** → **Model Context Protocol (MCP)** →
**Configure**. This opens `mcp.json`: paste [`examples/copilot/mcp.json`](examples/copilot/mcp.json)
with your two paths, and save.

**Check it's running / restart it:** in Copilot Chat (Agent mode) click the **tools icon** (sliders)
next to the model picker. The **Configure Tools** dialog lists `playwright-fixer` as **Running** with
**14 tools, 2 prompts**, and has **Stop** and **Restart** links. Use **Restart** after `git pull` or
after editing `mcp.json`.

**5. Use it:** open Copilot Chat, switch the mode to **Agent**, and ask *"Run the tests and fix the
failing ones"*. Copilot asks before each tool call; approve `apply_fix` only for a diff you agree with.

### Other AI plugins
The server is a standard stdio MCP server, so the same command works in any client
(some use `mcpServers` as the top-level key instead of `servers`):

```json
{ "mcpServers": { "playwright-fixer": {
    "command": "/Users/you/AI/QA_playwrightMCP/.venv/bin/playwright-fixer",
    "env": { "PW_PROJECT_DIR": "/Users/you/AI/playwright-pom-saucedemo-com" } } } }
```
- **Claude Code** (JetBrains plugin / terminal): `claude mcp add playwright-fixer -e PW_PROJECT_DIR=$PWD -- ~/AI/QA_playwrightMCP/.venv/bin/playwright-fixer`
- **JetBrains AI Assistant** and **DevoxxGenie** (works with a Groq key): add the JSON above in their MCP settings.

### Using a local AI (no cloud): Ollama + DevoxxGenie
If the company doesn't allow cloud AI, the model can run on your own machine:
1. Install [Ollama](https://ollama.com) and pull a model that handles tool calls, e.g.
   `ollama pull qwen2.5-coder:14b` (16 GB RAM or more; `qwen2.5-coder:7b` on smaller machines).
2. IntelliJ → Settings → Plugins → Marketplace → **DevoxxGenie** → Install.
3. DevoxxGenie settings: choose **Ollama** as the provider and pick the model; under **MCP**, enable MCP
   and add a server with the command `…/.venv/bin/playwright-fixer` and the env
   `PW_PROJECT_DIR=<your test project>`.
4. Chat as usual (*"Run the tests and fix TC-004"*). Nothing leaves your machine. Local models are slower
   and weaker at diagnosis than cloud ones, so `suggest_locator_fix` and `triage_failures` (which need no
   AI) do more of the work.

### No AI at all: the command line
The same checks run in a terminal or a CI job without any AI plugin:
```bash
cd ~/AI/playwright-pom-saucedemo-com          # or pass --project <folder>
playwright-fixer triage                        # flaky vs real failures, grouped by cause (exit 1 on real failures)
playwright-fixer explain TC-004                # why it failed: lines, locators, hints, cause type, memory
playwright-fixer suggest TC-004                # proposes a locator fix from the live page, asks y/N before applying
playwright-fixer inspect /cart.html            # working locators on a page
playwright-fixer fixes | apply <id> | undo <id>
playwright-fixer recall checkout | note "Checkout ids change every release" --test TC-004
playwright-fixer run -g TC-004 | elements cart
```
Without arguments `playwright-fixer` starts the MCP server (that's how IDEs run it). In CI, add
`--fail-on-flaky` to `triage` to fail the build on flaky tests too. On Windows the command is
`.venv\Scripts\playwright-fixer.exe`.

Every tool also takes an optional `project_dir`, so one server can work on several projects.

## How it works

```
pwmcp/
  server.py         MCP tools, prompts and instructions (MCP Python SDK 2.x, stdio)
  runner.py         runs the tests (Playwright: JSON reporter; Selenium: via selenium.py); parses results,
                    stack frames and error-context.md (page snapshot); builds failure details and hints
  selenium.py       mvn test with -Dtest selection, Surefire XML, Java stack frames, Selenium hints
  triage.py         re-runs failures (flaky vs real), classifies causes, groups shared root causes
  memory.py         fixes and their outcome, flaky history and notes (.pwmcp/memory.json)
  inspector.py      inspect_page: inspect_page.js inside a Playwright project (its own LoginPage),
  inspect_py.py     or Python Playwright for Selenium projects (logs in via LoginPage's JSON + .env)
  fixes.py          propose → apply → undo, with diffs, syntax checks (JSON, JS, Java, XML), conflict check, backups
  project.py        project kind and location, path safety (.env/node_modules/target blocked), object-repository search
```

Fixes, backups, the last run, triage reports and the memory are kept in `<project>/.pwmcp/` (git-ignored
automatically). The memory is per machine; copy `.pwmcp/memory.json` to share it with a colleague.

## Tests

```bash
pip install -e ".[dev]"
pytest
```
- `tests/test_core.py`: path safety, repository search, proposal validation, apply/undo and conflict
  rules, report parsing, hints.
- `tests/test_selenium.py`: Selenium projects: detection, Maven test selection, Surefire parsing, failure
  details, cause classification, triage, Java fixes, compile errors, and a real `inspect_page` login. Maven
  is replaced by `tests/fake_mvn.py`, which writes real-format Surefire reports.
- `tests/test_memory.py`: fixes and whether they held (worked / didn't / undone), flaky history, notes,
  and what a failure is shown.
- `tests/test_cli.py`: the command line (run, explain, suggest, apply only with a yes, triage, undo, notes)
  and AI-free locator suggestions on a Playwright project and a Selenium project against the practice shop.
- `tests/test_mcp.py`: **end to end over real MCP**. It starts the server over stdio like an IDE does,
  breaks a locator in a generated project, then runs → diagnoses → inspects → proposes → applies → re-runs
  green against a local practice shop, then shows that the next failure on that element brings up the fix
  from memory. A triage run groups two tests broken by one locator and spots a flaky test (needs Node.js;
  set `PW_TEST_VERSION` to pin `@playwright/test` to your installed browser build).

Tested with MCP clients from SDK 1.x and 2.x (protocol 2025-11-25 and newer).

## Limitations
- The AI's diagnosis is only as good as the model; the server makes sure it has the facts (error,
  code, locators, live page) and that it can't change code without you.
- Tests that depend on data or timing outside the browser (emails, back-end jobs) can be run and
  explained, but their fixes usually need a human.
- Selenium: the page snapshot is the screenshot BaseTest saves (no accessibility snapshot); `inspect_page`
  needs Python Playwright's Chromium (step 1). Flaky detection re-runs tests, so a slow suite takes longer
  to triage: use `spec` or `grep` to triage part of it.
