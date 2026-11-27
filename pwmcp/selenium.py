"""Run Selenium (Java + TestNG + Maven) tests and turn the Surefire reports into what an AI needs to
diagnose a failure: the error, the failing Java lines, the page-object elements on them, the
screenshot BaseTest saves, and hints for the common Selenium exceptions.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from .project import Project, ProjectError
from .runner import MAX_ERROR, TestOutcome, clean

TEST_SRC = "src/test/java"
JAVA_FRAME = re.compile(r"at\s+([\w$.]+)\.([\w$<>]+)\(([\w$]+\.java):(\d+)\)")
# CartPage.CHECKOUT_BUTTON in a test line, e.g. cartPage.click(CartPage.CHECKOUT_BUTTON)
PAGE_CONSTANT = re.compile(r"\b([A-Z]\w*Page)\.([A-Z][A-Z0-9_]+)\b")
TEST_ANNOTATION = re.compile(
    r"@Test\s*(?:\((?P<args>[^)]*)\))?\s*(?:@\w+(?:\([^)]*\))?\s*)*public\s+void\s+(?P<method>\w+)\s*\(", re.S)
DESCRIPTION = re.compile(r'description\s*=\s*"((?:[^"\\]|\\.)*)"')


# ------------------------------------------------------------- the tests in the project

def test_methods(project: Project) -> list[dict]:
    """Every @Test method: {class (FQN), simple, method, description, file, line}."""
    out = []
    src = project.root / TEST_SRC
    for f in sorted(src.rglob("*.java")):
        text = f.read_text(encoding="utf-8", errors="replace")
        if "@Test" not in text:
            continue
        pkg = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.M)
        simple = f.stem
        fqn = f"{pkg.group(1)}.{simple}" if pkg else simple
        for m in TEST_ANNOTATION.finditer(text):
            d = DESCRIPTION.search(m.group("args") or "")
            out.append({
                "class": fqn, "simple": simple, "method": m.group("method"),
                "description": d.group(1) if d else "", "file": project.rel(f),
                "line": text.count("\n", 0, m.start("method")) + 1,
            })
    return out


def title_of(t: dict) -> str:
    return f"{t['simple']} › {t['description'] or t['method']}"


def _selection(project: Project, spec: str, grep: str, targets: list[str] | None) -> list[dict]:
    methods = test_methods(project)
    if not methods:
        raise ProjectError(f"No @Test methods found under {TEST_SRC}.")
    if targets:
        wanted = set(targets)
        return [t for t in methods if f"{t['file']}:{t['line']}" in wanted]
    chosen = methods
    if spec:
        project.path(spec)  # validates the path
        chosen = [t for t in chosen if t["file"] == project.rel(project.root / spec) or t["simple"] == Path(spec).stem]
    if grep:
        g = grep.lower()
        chosen = [t for t in chosen if g in t["description"].lower() or g in t["method"].lower() or g in t["simple"].lower()]
    return chosen


# ------------------------------------------------------------- running

def run_tests(project: Project, spec: str = "", grep: str = "", targets: list[str] | None = None,
              timeout: int = 1800) -> list[TestOutcome]:
    problems = project.setup_problems()
    if problems:
        raise ProjectError(" ".join(problems))
    chosen = _selection(project, spec, grep, targets)
    if not chosen:
        raise ProjectError(f"No test matches {grep or spec!r}. Check the test id or the file name.")
    every = len(chosen) == len(test_methods(project)) and not (spec or grep or targets)

    reports = project.root / "target" / "surefire-reports"
    shutil.rmtree(reports, ignore_errors=True)
    shots = project.root / "target" / "screenshots"
    shutil.rmtree(shots, ignore_errors=True)
    cmd = [project.maven(), "-B", "test", "-Dsurefire.failIfNoSpecifiedTests=false", "-DtrimStackTrace=false"]
    if not every:
        by_class: dict[str, list[str]] = {}
        for t in chosen:
            by_class.setdefault(t["class"], []).append(t["method"])
        cmd.append("-Dtest=" + ",".join(f"{c}#{'+'.join(ms)}" for c, ms in by_class.items()))
    env = {**os.environ, "MAVEN_OPTS": os.getenv("MAVEN_OPTS", "") + " -Djansi.passthrough=true"}
    try:
        proc = subprocess.run(cmd, cwd=project.root, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ProjectError(f"The Maven run took longer than {timeout} s and was stopped.")
    output = clean(proc.stdout + "\n" + proc.stderr)
    xmls = sorted(reports.glob("TEST-*.xml")) if reports.exists() else []
    if not xmls:
        raise ProjectError(build_problem(output))
    outcomes = parse_reports(project, xmls, chosen)
    if not outcomes:
        raise ProjectError("Maven ran, but no tests ran. " + build_problem(output))
    return outcomes


def build_problem(output: str) -> str:
    """Why Maven produced no test reports, in plain words."""
    errors = [ln for ln in output.splitlines() if ln.startswith("[ERROR]") and ln.strip() != "[ERROR]"]
    compile_errors = [re.sub(r"^\[ERROR\]\s*", "", ln) for ln in errors if re.search(r"\.java:\[\d+", ln)]
    if "COMPILATION ERROR" in output or compile_errors:
        return ("The Java code doesn't compile, so no test ran:\n" + "\n".join(compile_errors[:10]) +
                "\nFix the compile error first (read_file the file at that line).")
    if re.search(r"Could not (resolve|transfer)|Non-resolvable|repo\.maven\.apache\.org", output):
        return ("Maven couldn't download the project's dependencies. Check the internet connection (or the "
                "company proxy in ~/.m2/settings.xml) and run `mvn test-compile` once in a terminal.")
    if "SessionNotCreated" in output or "session not created" in output.lower():
        return ("The browser couldn't start: the browser and its driver don't match or the browser isn't "
                "installed. Update Chrome, or set BROWSER in .env to one that is installed.")
    tail = "\n".join(errors[-12:]) or output[-2500:]
    return f"Maven didn't produce test reports. Output:\n{tail}"


def parse_reports(project: Project, xmls: list[Path], chosen: list[dict] | None = None) -> list[TestOutcome]:
    methods = {(t["class"], t["method"]): t for t in test_methods(project)}
    out: list[TestOutcome] = []
    seen: set[tuple[str, str]] = set()
    for xml in xmls:
        try:
            root = ET.parse(xml).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            cls, name = case.get("classname", ""), case.get("name", "")
            name = re.sub(r"\(.*\)$|\[.*\]$", "", name)  # data-provider suffixes
            key = (cls, name)
            if key in seen:
                continue
            seen.add(key)
            t = methods.get(key) or {"class": cls, "simple": cls.rsplit(".", 1)[-1], "method": name,
                                     "description": "", "file": _class_file(project, cls), "line": 0}
            o = TestOutcome(title=title_of(t), file=t["file"], line=t["line"], status="passed",
                            duration_ms=int(float(case.get("time", "0") or 0) * 1000))
            bad = case.find("failure")
            if bad is None:
                bad = case.find("error")
            skipped = case.find("skipped")
            if bad is not None:
                o.status = "failed"
                kind = bad.get("type", "")
                msg = clean(bad.get("message", "") or "")
                body = clean(bad.text or "")
                short = kind.rsplit(".", 1)[-1]
                o.error = (f"{short}: {msg}" if msg else body.splitlines()[0] if body else short)[:MAX_ERROR]
                if "timeout" in short.lower() and "waiting for" not in o.error and "Expected condition failed" in body:
                    o.error = body.splitlines()[0][:MAX_ERROR]
                o.frames = java_frames(project, body)
                spec_frame = next(((f, n) for f, n in o.frames if f == o.file), None)
                if spec_frame:
                    o.error_file, o.error_line = spec_frame
                elif o.frames:
                    o.error_file, o.error_line = o.frames[0]
                shot = project.root / "target" / "screenshots" / f"{name}.png"
                if shot.exists():
                    o.screenshot = project.rel(shot)
            elif skipped is not None:
                o.status = "skipped"
                o.note = clean(skipped.get("message", "") or "")
            out.append(o)
    order = {(t["file"], t["line"]): i for i, t in enumerate(chosen or [])}
    out.sort(key=lambda o: (order.get((o.file, o.line), 10**6), o.file, o.line))
    return out


def _class_file(project: Project, fqn: str) -> str:
    p = project.root / TEST_SRC / (fqn.split("$")[0].replace(".", "/") + ".java")
    return project.rel(p)


def java_frames(project: Project, stack: str) -> list[tuple[str, int]]:
    """Stack frames in the project's own Java files, innermost first."""
    frames = []
    for m in JAVA_FRAME.finditer(stack):
        fqn = m.group(1)
        p = project.root / TEST_SRC / (fqn.split("$")[0].replace(".", "/") + ".java")
        if not p.exists():
            continue
        item = (project.rel(p), int(m.group(4)))
        if item not in frames:
            frames.append(item)
    return frames


# ------------------------------------------------------------- details for the AI

def elements_on_lines(project: Project, code: str) -> list[dict]:
    used = []
    for page, const in PAGE_CONSTANT.findall(code):
        e = project.element(page, const)
        if e and e not in used:
            used.append(e)
    return used


def diagnose(project: Project, error: str) -> list[str]:
    e = error.lower()
    hints = []
    if "no login credentials" in e:
        hints.append("Project setup problem, not a test bug: create .env from .env.example and set APP_USERNAME / APP_PASSWORD.")
    if "didn't succeed: still on the login page" in e:
        hints.append("The app rejected the login. Check APP_USERNAME / APP_PASSWORD in .env (don't change the code).")
    if "sessionnotcreated" in e or "session not created" in e:
        hints.append("The browser didn't start (browser/driver mismatch or not installed). Update the browser or "
                     "change BROWSER in .env; this is not a test bug.")
    by = re.search(r"By\.(cssSelector|xpath|id|name|className|linkText): (.+?)(?:\s+\(tried for|\s*$|\n)", error)
    if by and ("timeoutexception" in e or "nosuchelement" in e or "waiting for" in e):
        found = project.elements_matching(by.group(2))
        where = ""
        if found:
            f = found[0]
            where = f" It is {project.use(f['page'], f['name'])} ({f.get('strategy')}={f.get('value')!r}) in {f['file']}."
        hints.append(
            f"Selenium never found {by.group(1)} {by.group(2).strip()}.{where} Open the page with inspect_page to "
            "see the element's real locator, then fix the value in the object repository JSON (one place, "
            "every test using it is fixed)."
        )
    elif "nosuchelement" in e or ("timeoutexception" in e and "waiting for" in e):
        hints.append("An element never appeared. Call inspect_page on the page the test was on and compare locators.")
    if "is not in the" in e and "object repository" in e:
        hints.append("The code asks for an element name the JSON doesn't have: add it to the object repository, "
                     "or use the right constant (find_elements).")
    if "staleelementreference" in e:
        hints.append("The page redrew between finding and using the element. Add <page>.waitForPage() after the "
                     "step that navigates, before the failing step.")
    if "elementclickintercepted" in e:
        hints.append("Something covers the element (a banner, overlay or spinner). Wait for it to disappear, or "
                     "close it, before clicking.")
    if "assertionerror" in e or "expected [" in e:
        m = re.search(r"expected \[(.*?)\] but found \[(.*?)\]", error, re.S)
        if m:
            hints.append(f"Assertion: expected [{m.group(1)[:120]}] but the app showed [{m.group(2)[:120]}]. The "
                         "element works; either the expected value in test-data/TestData.xlsx is out of date or "
                         "the app has a defect. Check the requirement before changing the test.")
        else:
            hints.append("An assertion failed: the element was found but its state or text differs from what the "
                         "test expects. Check the expected value (test data) against the requirement.")
    return hints
