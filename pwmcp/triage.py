"""Triage a test run: re-run the failures to separate flaky tests from real failures, sort the real
ones by cause, and group failures that share one root cause (one broken locator can fail many tests).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime

from . import memory, runner
from .project import Project, ProjectError
from .runner import TestOutcome

CATEGORIES = {
    "setup": "Setup or environment: not a test bug, fix the machine or .env",
    "locator": "Element not found: a locator is out of date",
    "navigation": "Wrong page: a step didn't lead where the test expects",
    "assertion": "Value or text differs: test data out of date, or an app defect",
    "code": "Error in the test code",
    "timeout": "Timed out",
    "other": "Other",
}
ORDER = list(CATEGORIES)

PW_LOCATOR = re.compile(r"(getBy\w+\([^)]*\)|locator\([^)]*\))")
SE_LOCATOR = re.compile(r"By\.(?:cssSelector|xpath|id|name|className|linkText): ([^\n(]+?)(?:\s+\(tried for|\s*$|\n)")


def classify(project: Project, o: TestOutcome) -> tuple[str, str]:
    """(category, signature): failures with the same signature most likely share one root cause."""
    e = o.error or ""
    low = e.lower()
    first = e.strip().splitlines()[0] if e.strip() else o.status

    setup_marks = ("no login credentials", "still on the login page", "executable doesn't exist",
                   "npx playwright install", "sessionnotcreated", "session not created", "cannot find module",
                   "err_connection_refused", "econnrefused", "err_name_not_resolved", "net::err_",
                   "unknownhostexception", "connection refused")
    if any(m in low for m in setup_marks):
        return "setup", _norm(first)

    if "is not in the" in low and "object repository" in low:
        return "locator", _norm(first)
    m = SE_LOCATOR.search(e)
    if m and ("nosuchelement" in low or "timeout" in low or "waiting for" in low):
        return "locator", _locator_signature(project, m.group(1).strip())
    m = PW_LOCATOR.search(e)
    if m and ("strict mode violation" in low or "waiting for" in low or "element(s) not found" in low
              or "not found" in low):
        if "strict mode violation" in low:
            return "locator", "strict mode: " + _locator_signature(project, m.group(1))
        return "locator", _locator_signature(project, m.group(1))
    if "nosuchelement" in low:
        return "locator", _norm(first)

    spec_line = runner._lines(project, o.error_file or o.file, o.error_line, o.error_line) if o.error_line else ""
    if "tohaveurl" in low or "waitforurl" in low or ".waitForPage()" in spec_line:
        return "navigation", f"page not reached at {o.error_file or o.file}:{o.error_line}"

    if ("assertionerror" in low or "expected [" in low or "expect(" in low or "expected:" in low
            or "expected substring" in low or "expected string" in low or "received:" in low):
        return "assertion", _norm(first)

    if any(m in low for m in ("typeerror", "referenceerror", "syntaxerror", "nullpointerexception",
                              "cannot read properties", "is not a function", "illegalargumentexception",
                              "classcastexception")):
        return "code", _norm(first)

    if "timeout" in low or o.status == "timedOut":
        return "timeout", _norm(first)
    return "other", _norm(first)


def _norm(text: str) -> str:
    text = re.sub(r"\d+(\.\d+)?\s*(ms|s|second\(s\))", "N", text)
    return re.sub(r"\s+", " ", text).strip()[:160]


def _locator_signature(project: Project, locator: str) -> str:
    """Name the repository element behind a locator when we can: one element = one fix."""
    found = project.elements_matching(locator)
    if found:
        f = found[0]
        return f"{project.use(f['page'], f['name'])} ({f.get('strategy')}={f.get('value')!r}) in {f['file']}"
    return locator.strip()


# ------------------------------------------------------------- the triage run

@dataclass
class Result:
    outcomes: list[TestOutcome]
    flaky: list[tuple[TestOutcome, int, int]] = field(default_factory=list)   # outcome, passed, reruns
    failing: list[tuple[TestOutcome, str, str]] = field(default_factory=list)  # outcome, category, signature
    rerun_note: str = ""


def triage(project: Project, spec: str = "", grep: str = "", reruns: int = 2) -> Result:
    reruns = max(0, min(int(reruns), 5))
    outcomes = runner.run_tests(project, spec, grep)
    memory.observe_run(project, outcomes)
    failed = [o for o in outcomes if o.failed]
    res = Result(outcomes)
    passes = {o.id: 0 for o in failed}
    done = 0
    for _ in range(reruns if failed else 0):
        try:
            again = runner.run_tests(project, targets=[o.id for o in failed], save=False)
        except ProjectError as e:
            res.rerun_note = f"Re-runs stopped early: {e}"
            break
        done += 1
        for a in again:
            if a.id in passes and a.status == "passed":
                passes[a.id] += 1
    for o in failed:
        if passes[o.id]:
            res.flaky.append((o, passes[o.id], done))
            memory.record_flaky(project, o.title, passes[o.id], done)
        else:
            cat, sig = classify(project, o)
            res.failing.append((o, cat, sig))
    (project.state_dir / "last-triage.json").write_text(json.dumps({
        "date": datetime.now().isoformat(timespec="seconds"),
        "flaky": [o.title for o, _, _ in res.flaky],
        "failing": [{"test": o.title, "category": c, "signature": s} for o, c, s in res.failing],
    }, indent=1))
    return res


def report(project: Project, res: Result) -> str:
    total = len(res.outcomes)
    passed = sum(o.status == "passed" for o in res.outcomes)
    skipped = sum(o.status == "skipped" for o in res.outcomes)
    lines = [f"TRIAGE of {total} {project.label} tests: {passed} passed, {len(res.failing)} failing every time, "
             f"{len(res.flaky)} flaky, {skipped} skipped."]
    if res.rerun_note:
        lines.append(res.rerun_note)
    if not res.failing and not res.flaky:
        lines.append("Nothing to fix.")

    groups: dict[tuple[str, str], list[TestOutcome]] = {}
    for o, cat, sig in res.failing:
        groups.setdefault((cat, sig), []).append(o)
    if groups:
        lines += ["", "REAL FAILURES (failed on every re-run), grouped by cause:"]
        n = 0
        for cat in ORDER:
            for (c, sig), tests in groups.items():
                if c != cat:
                    continue
                n += 1
                share = f"  -> one root cause, {len(tests)} tests" if len(tests) > 1 else ""
                lines.append(f"{n}. [{cat}] {CATEGORIES[cat]}")
                lines.append(f"   cause: {sig}{share}")
                for o in tests:
                    lines.append(f"   - {o.title}  ({o.id})")
                mem = memory.related(project, tests[0].title, signature=sig)
                lines += [f"   memory: {m}" for m in mem[:3]]
    if res.flaky:
        lines += ["", "FLAKY (failed once, then passed on a re-run). Not a broken locator: look for missing waits, "
                      "test data shared between tests, or a slow environment:"]
        for o, p, r in res.flaky:
            times = memory.flaky_count(project, o.title)
            seen = f"; flaky {times} times so far" if times > 1 else ""
            first = o.error.splitlines()[0] if o.error else o.status
            lines.append(f"- {o.title}  ({o.id}): passed {p} of {r} re-runs{seen}\n    first failure: {first[:160]}")
    if res.failing:
        lines += ["", "Next: fix the groups top-down (setup first, then shared locators). Call get_failure_details "
                      "with one test from a group; one fix to a shared locator fixes the whole group."]
    text = "\n".join(lines)
    (project.state_dir / "triage-report.md").write_text(
        f"# Test triage, {datetime.now():%Y-%m-%d %H:%M}\n\n```\n{text}\n```\n", encoding="utf-8")
    return text + f"\n\n(Report saved to {project.rel(project.state_dir / 'triage-report.md')}.)"
