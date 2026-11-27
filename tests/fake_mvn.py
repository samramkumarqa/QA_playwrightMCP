"""A stand-in for `mvn test` that writes Surefire reports, so Selenium support can be tested without
Maven Central, Chrome or chromedriver.

The scenario is a JSON file named by FAKE_MVN_SCENARIO:
  {"all": ["com.x.FR01Test#method", ...],             # tests in a full run, in order
   "results": {"com.x.FR03Test#tc004...": [<run 1>, <run 2>, ...]},   # default: pass
   "compile_error": "", "calls": "<file that logs each call>"}
A result is "pass", "skip:<message>", or {"type": ..., "message": ..., "trace": ...}; the last one
repeats for later runs. A failure also writes target/screenshots/<method>.png like BaseTest does.
"""

import json
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr


def main() -> int:
    scenario = json.loads(Path(os.environ["FAKE_MVN_SCENARIO"]).read_text())
    args = sys.argv[1:]
    with open(scenario["calls"], "a") as log:
        log.write(json.dumps(args) + "\n")
    if scenario.get("compile_error"):
        print("[INFO] Scanning for projects...")
        print("[ERROR] COMPILATION ERROR : ")
        print(f"[ERROR] {scenario['compile_error']}")
        print("[INFO] BUILD FAILURE")
        return 1
    selected = scenario["all"]
    for a in args:
        if a.startswith("-Dtest="):
            selected = []
            for part in a[len("-Dtest="):].split(","):
                cls, methods = part.split("#")
                selected += [f"{cls}#{m}" for m in methods.split("+")]
    counts_file = Path(scenario["calls"]).with_suffix(".counts")
    counts = json.loads(counts_file.read_text()) if counts_file.exists() else {}
    cases, failures, skips = [], 0, 0
    for t in selected:
        cls, method = t.split("#")
        n = counts.get(t, 0)
        counts[t] = n + 1
        runs = scenario.get("results", {}).get(t, ["pass"])
        r = runs[min(n, len(runs) - 1)]
        body = ""
        if isinstance(r, dict):
            failures += 1
            body = (f'<failure message={quoteattr(r["message"])} type={quoteattr(r["type"])}>'
                    f'{escape(r["trace"])}</failure>')
            shots = Path("target/screenshots")
            shots.mkdir(parents=True, exist_ok=True)
            (shots / f"{method}.png").write_bytes(b"\x89PNG fake")
        elif r.startswith("skip:"):
            skips += 1
            body = f'<skipped message={quoteattr(r[5:])} type="org.testng.SkipException"/>'
        cases.append(f'  <testcase name="{method}" classname="{cls}" time="1.234">{body}</testcase>')
    counts_file.write_text(json.dumps(counts))
    reports = Path("target/surefire-reports")
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "TEST-TestSuite.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="TestSuite" tests="{len(cases)}" '
        f'failures="{failures}" skipped="{skips}" errors="0">\n' + "\n".join(cases) + "\n</testsuite>\n")
    print(f"[INFO] Tests run: {len(cases)}, Failures: {failures}, Errors: 0, Skipped: {skips}")
    print("[INFO] BUILD FAILURE" if failures else "[INFO] BUILD SUCCESS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
