"""Command-line mode: the fixer's checks without any AI, in a terminal or a CI job.

    playwright-fixer triage                  run, re-run failures, report flaky vs real by cause
    playwright-fixer explain TC-004          why a test failed (+ what memory knows)
    playwright-fixer suggest TC-004          suggest a locator fix from the live page; asks before applying
    playwright-fixer inspect /cart.html      real locators on a page
    playwright-fixer run -g TC-004 | fixes | apply ID | undo ID | recall checkout | note "..." | elements cart

Without a command, playwright-fixer starts the MCP server for an AI plugin (that's how IDEs run it).
The project is --project DIR, else PW_PROJECT_DIR, else the current folder.
"""

from __future__ import annotations

import argparse
import sys

from . import fixes, inspector, memory, runner, service, suggest, triage
from .project import Project, ProjectError


def _ask(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(f"{question} (not asked: no terminal; pass --yes to apply)")
        return False
    return input(f"{question} [y/N] ").strip().lower() in {"y", "yes"}


def _print_fix(fx: dict) -> None:
    print(f"Proposed fix {fx['id']} for {fx['file']} (nothing written yet).")
    print(f"Reason: {fx['reason']}\n")
    print(fx["diff"])


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="playwright-fixer", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--project", default="", help="test project folder (default: PW_PROJECT_DIR or current folder)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run tests and list pass/fail")
    r.add_argument("--spec", default="", help="one test file")
    r.add_argument("-g", "--grep", default="", help="only tests whose title matches, e.g. TC-004")

    t = sub.add_parser("triage", help="run, re-run failures, and report flaky vs real failures by cause")
    t.add_argument("--spec", default="")
    t.add_argument("-g", "--grep", default="")
    t.add_argument("--reruns", type=int, default=2, help="re-runs per failure, 0-5 (default 2)")
    t.add_argument("--fail-on-flaky", action="store_true", help="exit 1 for flaky tests too (CI)")

    e = sub.add_parser("explain", help="why a test failed in the last run")
    e.add_argument("test", nargs="?", default="", help="TC id or part of the title (default: first failure)")

    s = sub.add_parser("suggest", help="suggest a fix for an out-of-date locator, without AI")
    s.add_argument("test", nargs="?", default="")
    s.add_argument("--run", action="store_true", help="run the test first instead of using the last run")
    s.add_argument("--yes", action="store_true", help="apply without asking (only if you trust the suggestion)")
    s.add_argument("--verify", action="store_true", help="after applying, run the test again")

    i = sub.add_parser("inspect", help="list a page's elements with working locators")
    i.add_argument("path", nargs="?", default="/", help="URL path, e.g. /cart.html")
    i.add_argument("--no-login", action="store_true")

    sub.add_parser("fixes", help="proposed and applied fixes")
    a = sub.add_parser("apply", help="apply a proposed fix (asks first)")
    a.add_argument("fix_id")
    a.add_argument("--yes", action="store_true")
    u = sub.add_parser("undo", help="undo an applied fix")
    u.add_argument("fix_id")

    rc = sub.add_parser("recall", help="search the memory: fixes, flaky tests, notes")
    rc.add_argument("query", nargs="?", default="")
    n = sub.add_parser("note", help="keep a note in the memory")
    n.add_argument("text")
    n.add_argument("--test", default="")
    el = sub.add_parser("elements", help="search the object repository")
    el.add_argument("query")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        p = Project.locate(args.project)
        return _dispatch(p, args)
    except ProjectError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


def _dispatch(p: Project, args) -> int:
    if args.cmd == "run":
        outcomes = runner.run_tests(p, args.spec, args.grep)
        memory.observe_run(p, outcomes)
        print(f"{p.label} project.\n" + runner.summarize(outcomes).replace("Call get_failure_details with a test "
              "title (e.g. its TC id)", "Run `playwright-fixer explain <TC id>`"))
        return 1 if any(o.failed for o in outcomes) else 0

    if args.cmd == "triage":
        res = triage.triage(p, args.spec, args.grep, args.reruns)
        print(triage.report(p, res).replace("Call get_failure_details with one test from a group",
                                            "Run `playwright-fixer explain <TC id>` for one test from a group"))
        return 1 if res.failing or (args.fail_on_flaky and res.flaky) else 0

    if args.cmd == "explain":
        print(service.explain(p, args.test))
        return 0

    if args.cmd == "suggest":
        if args.run:
            memory.observe_run(p, runner.run_tests(p, grep=args.test))
        s = suggest.suggest_for(p, args.test)
        if not s.get("ok"):
            print(s["message"])
            return 1
        _print_fix(s["fix"])
        if _ask(f"Apply fix {s['fix']['id']}?", args.yes):
            fixes.apply_fix(p, s["fix"]["id"])
            print(f"Applied. Undo with: playwright-fixer undo {s['fix']['id']}")
            if args.verify:
                outcomes = runner.run_tests(p, grep=args.test)
                memory.observe_run(p, outcomes)
                print(runner.summarize(outcomes))
                return 1 if any(o.failed for o in outcomes) else 0
        else:
            print(f"Not applied. Apply later with: playwright-fixer apply {s['fix']['id']}")
        return 0

    if args.cmd == "inspect":
        print(inspector.inspect_page(p, args.path, not args.no_login))
        return 0

    if args.cmd == "fixes":
        items = fixes.list_fixes(p)
        print("\n".join(f"- {f['id']} [{f['status']}] {f['file']}: {f['reason']}" for f in items) or "No fixes yet.")
        return 0

    if args.cmd == "apply":
        fx = next((f for f in fixes.list_fixes(p) if f["id"] == args.fix_id.strip()), None)
        if fx is None:
            raise ProjectError(f"No proposed fix with id {args.fix_id!r}. Run `playwright-fixer fixes`.")
        print(f"{fx['file']}: {fx['reason']}")
        if not _ask(f"Apply fix {fx['id']}?", args.yes):
            print("Not applied.")
            return 1
        fixes.apply_fix(p, fx["id"])
        print(f"Applied. Undo with: playwright-fixer undo {fx['id']}")
        return 0

    if args.cmd == "undo":
        fx = fixes.undo_fix(p, args.fix_id)
        print(f"Undid fix {fx['id']}: {fx['file']} is back to its previous content.")
        return 0

    if args.cmd == "recall":
        print(memory.recall(p, args.query))
        return 0

    if args.cmd == "note":
        n = memory.add_note(p, args.text, args.test)
        print(f"Noted ({n['id']}).")
        return 0

    if args.cmd == "elements":
        hits = p.find_elements(args.query)
        print("\n".join(f"- {h['use']}: {h.get('strategy')}={h.get('value')!r} ({h.get('kind')}) [{h['file']}]"
                        for h in hits) or f"No element matches {args.query!r}.")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
