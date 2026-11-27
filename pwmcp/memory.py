"""The fixer's memory of a project: every applied fix (and whether it held), tests that turned out
flaky, and notes the team asked it to keep. Stored in <project>/.pwmcp/memory.json, so it lasts
across IDE sessions and AI chats. The AI sees the relevant part automatically in
get_failure_details and triage, and can search it with recall.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime

from .project import Project

TC_ID = re.compile(r"\b[A-Z]{2,5}-\d+\b")
MAX_ITEMS = 500


def _path(project: Project):
    return project.state_dir / "memory.json"


def load(project: Project) -> dict:
    f = _path(project)
    data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    data.setdefault("fixes", [])
    data.setdefault("flaky", {})
    data.setdefault("notes", [])
    return data


def save(project: Project, data: dict) -> None:
    data["fixes"] = data["fixes"][-MAX_ITEMS:]
    data["notes"] = data["notes"][-MAX_ITEMS:]
    _path(project).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _short(text: str, n: int = 160) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def test_key(title: str) -> str:
    """A test's stable name: its test case id when it has one (TC-004), else its title.

    Titles also carry the requirement ("FR-03 › TC-004: …"), so a TC- id wins over other ids."""
    ids = TC_ID.findall(title or "")
    if not ids:
        return (title or "").strip()
    return next((i for i in ids if i.startswith("TC-")), ids[-1])


# ------------------------------------------------------------- recording

def remember_diagnosis(project: Project, test: str, category: str, signature: str, error: str) -> None:
    """The failure the AI looked at last, so an applied fix can be linked to it."""
    (project.state_dir / "last-diagnosis.json").write_text(json.dumps(
        {"test": test, "category": category, "signature": signature, "error": _short(error, 300)}))


def record_fix(project: Project, fix: dict) -> None:
    diag = {}
    f = project.state_dir / "last-diagnosis.json"
    if f.exists():
        diag = json.loads(f.read_text())
    test = fix.get("test") or diag.get("test", "")
    same = test_key(test) == test_key(diag.get("test", ""))  # the diagnosis was about this test
    data = load(project)
    data["fixes"].append({
        "id": fix["id"], "date": _today(), "file": fix["file"], "reason": fix.get("reason", ""),
        "old": _short(fix.get("old_text", ""), 200), "new": _short(fix.get("new_text", ""), 200),
        "test": test, "test_key": test_key(test),
        "category": diag.get("category", "") if same else "",
        "signature": diag.get("signature", "") if same else "",
        "status": "applied",  # applied -> confirmed (test passed afterwards) | still failing | undone
    })
    save(project, data)


def record_undo(project: Project, fix_id: str) -> None:
    data = load(project)
    for fx in data["fixes"]:
        if fx["id"] == fix_id:
            fx["status"] = "undone"
            fx["undone"] = _today()
    save(project, data)


def observe_run(project: Project, outcomes) -> None:
    """After a run: a fix whose test now passes is confirmed; one whose test still fails is noted."""
    data = load(project)
    by_key = {}
    for o in outcomes:
        by_key.setdefault(test_key(o.title), []).append(o)
    changed = False
    for fx in data["fixes"]:
        if fx["status"] not in {"applied", "still failing"} or not fx.get("test_key"):
            continue
        runs = by_key.get(fx["test_key"])
        if not runs:
            continue
        if all(o.status == "passed" for o in runs):
            fx["status"], fx["confirmed"] = "confirmed", _today()
            changed = True
        elif any(o.failed for o in runs) and fx["status"] == "applied":
            fx["status"] = "still failing"
            changed = True
    if changed:
        save(project, data)


def record_flaky(project: Project, title: str, passed: int, runs: int) -> dict:
    data = load(project)
    key = test_key(title)
    item = data["flaky"].setdefault(key, {"title": title, "times": 0, "history": []})
    item["title"] = title
    item["times"] += 1
    item["history"] = (item["history"] + [{"date": _today(), "passed": passed, "runs": runs}])[-20:]
    save(project, data)
    return item


def add_note(project: Project, text: str, test: str = "") -> dict:
    data = load(project)
    note = {"id": f"N{len(data['notes']) + 1}", "date": _today(), "text": text.strip(), "test": test.strip(),
            "created": time.time()}
    data["notes"].append(note)
    save(project, data)
    return note


# ------------------------------------------------------------- reading

def _fix_line(fx: dict) -> str:
    status = {"confirmed": "worked", "still failing": "did NOT make the test pass", "undone": "was UNDONE",
              "applied": "applied, not re-run yet"}.get(fx["status"], fx["status"])
    who = f" for {fx['test']}" if fx.get("test") else ""
    return (f"{fx['date']} fix {fx['id']}{who} in {fx['file']} ({status}): {fx['reason']}"
            f"\n    changed: {fx['old']!r} -> {fx['new']!r}")


def related(project: Project, title: str = "", files: list[str] | None = None, values: list[str] | None = None,
            signature: str = "") -> list[str]:
    """Memory lines that bear on one failure: same test, same file/element, or same error signature."""
    data = load(project)
    key = test_key(title)
    files = set(files or [])
    values = [v for v in (values or []) if v and len(v) >= 3]
    out = []
    for fx in reversed(data["fixes"]):
        same_test = key and fx.get("test_key") == key
        same_place = fx["file"] in files and any(v in fx["old"] or v in fx["new"] for v in values) if values else False
        same_error = signature and fx.get("signature") == signature
        if same_test or same_place or same_error:
            why = "same test" if same_test else "same element" if same_place else "same error"
            out.append(f"[{why}] " + _fix_line(fx))
    fl = data["flaky"].get(key) if key else None
    if fl:
        h = fl["history"][-1]
        out.append(f"[flaky] {fl['title']} has been flaky {fl['times']} time(s); last on {h['date']} "
                   f"(passed {h['passed']} of {h['runs']} re-runs).")
    for n in data["notes"]:
        if (key and (n.get("test") and test_key(n["test"]) == key or key in n["text"])):
            out.append(f"[note {n['id']}, {n['date']}] {n['text']}")
    return out[:8]


def recall(project: Project, query: str = "") -> str:
    data = load(project)
    words = [w for w in re.split(r"[^a-z0-9-]+", query.lower()) if len(w) >= 2]

    def hit(text: str) -> bool:
        t = text.lower()
        return not words or all(w in t for w in words)

    fixes = [fx for fx in data["fixes"] if hit(" ".join(str(fx.get(k, "")) for k in
                                                          ("test", "file", "reason", "old", "new", "signature", "category")))]
    flaky = [v for v in data["flaky"].values() if hit(v["title"])]
    notes = [n for n in data["notes"] if hit(n["text"] + " " + n.get("test", ""))]
    if not (fixes or flaky or notes):
        return f"Nothing in memory{' about ' + repr(query) if query else ' yet'}."
    parts = []
    if fixes:
        parts += [f"FIXES ({len(fixes)}):"] + [_fix_line(fx) for fx in reversed(fixes[-15:])]
    if flaky:
        parts += ["", "FLAKY TESTS:"] + [
            f"- {v['title']}: flaky {v['times']} time(s), last {v['history'][-1]['date']}"
            for v in sorted(flaky, key=lambda v: -v["times"])[:15]]
    if notes:
        parts += ["", "NOTES:"] + [f"- [{n['id']}, {n['date']}]{' ' + n['test'] + ':' if n.get('test') else ''} {n['text']}"
                                   for n in notes[-15:]]
    return "\n".join(parts).strip()


def flaky_count(project: Project, title: str) -> int:
    fl = load(project)["flaky"].get(test_key(title))
    return fl["times"] if fl else 0
