"""Suggest a fix for an out-of-date locator without AI.

For a test that failed because an element wasn't found (or matched several), take the element from
the object repository, open its page in a browser, and look for the element that is clearly the same
one today: same visible text or label, same kind, a similar test id, unique on the page. If one
candidate is clearly best, prepare the object-repository change as an ordinary proposed fix, which
is applied only after a person approves it.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher

from . import fixes, inspector, runner, triage
from .project import Project, ProjectError

KIND_TAGS = {
    "button": {"button"}, "link": {"a"}, "input": {"input", "textarea"}, "dropdown": {"select"},
    "checkbox": {"input"}, "radio": {"input"}, "text": {"span", "div", "p", "h1", "h2", "h3", "label", "li", "td"},
}
MIN_SCORE = 5.0
MIN_MARGIN = 1.5


class Suggestion(dict):
    """{ok, message, fix?, candidates}"""


def _quoted(description: str) -> str:
    m = re.search(r'"([^"]+)"', description or "")
    return m.group(1) if m else ""


def _kind_matches(kind: str, cand: dict) -> bool:
    tags = KIND_TAGS.get(kind)
    if not tags:
        return False
    if kind == "button" and cand.get("tag") == "input" and cand.get("type") in {"submit", "button", "reset"}:
        return True
    if kind in {"checkbox", "radio"}:
        return cand.get("tag") == "input" and cand.get("type") == kind
    return cand.get("tag") in tags


def score(element: dict, cand: dict) -> float:
    want = _quoted(element.get("description", "")).strip().lower()
    have = (cand.get("text") or cand.get("label") or "").strip().lower()
    s = 0.0
    if want and have == want:
        s += 5
    elif want and have and (want in have or have in want):
        s += 2
    if _kind_matches(element.get("kind", ""), cand):
        s += 2
    old = str(element.get("value", "")).lower()
    ident = (cand.get("testId") or cand.get("id") or "").lower()
    if old and ident:
        s += 3 * SequenceMatcher(None, old, ident).ratio()
    if not cand.get("unique"):
        s -= 4
    if not cand.get("visible", True):
        s -= 1
    return round(s, 2)


def repo_entry(cand: dict) -> tuple[str, str]:
    """The (strategy, value) the object repository should use for a candidate."""
    if cand.get("testId"):
        return "testId", cand["testId"]
    if cand.get("id"):
        return "css", f"#{cand['id']}"
    if cand.get("label"):
        return "label", cand["label"]
    if cand.get("placeholder"):
        return "placeholder", cand["placeholder"]
    return "text", cand.get("text", "")


def _still_works(element: dict, cand: dict) -> bool:
    strategy, value = repo_entry(cand)
    return strategy == element.get("strategy") and value == element.get("value") and cand.get("unique")


def failing_element(project: Project, o) -> dict | None:
    """The repository element a locator failure is about: named in the error, else used on the failing line."""
    found = project.elements_matching(o.error)
    if found:
        return found[0]
    f, n = (o.error_file, o.error_line) if o.error_line else (o.file, 0)
    line = runner._lines(project, f, n - 1, n) if n else ""
    if project.is_selenium:
        from .selenium import elements_on_lines

        used = elements_on_lines(project, line)
    else:
        used = [project.element(fx, name) for fx, name in runner.PAGE_MEMBER.findall(line)]
        used = [e for e in used if e]
    return used[-1] if used else None


def _pages_to_try(project: Project, element: dict) -> list[str]:
    repo = project.repository()
    own = repo.get(element["page"], {}).get("url", "")
    urls = [own] if own and ":id" not in own else []
    if not urls:  # shared elements (header, menu): try the pages that have a fixed URL
        urls = [d["url"] for name, d in repo.items()
                if d.get("url") and ":id" not in d["url"] and name not in {"LoginPage", element["page"]}][:3]
    return urls


def suggest_for(project: Project, test: str = "") -> Suggestion:
    o = runner.find_outcome(runner.last_outcomes(project), test)
    if not o.failed:
        return Suggestion(ok=False, message=f"{o.title} did not fail in the last run.")
    category, _ = triage.classify(project, o)
    if category != "locator":
        return Suggestion(ok=False, message=(
            f"{o.title} failed for a different reason ({category}: {triage.CATEGORIES[category]}), not an "
            "out-of-date locator, so there's no automatic suggestion. See the explanation for what to check."))
    element = failing_element(project, o)
    if not element:
        return Suggestion(ok=False, message="The failing locator isn't in the object repository, so it can't be "
                                            "matched. Check the failing line in the explanation.")
    use = project.use(element["page"], element["name"])
    urls = _pages_to_try(project, element)
    if not urls:
        return Suggestion(ok=False, message=f"{use} is on a page without a fixed URL, so it can't be opened "
                                            "directly. Use inspect_page on the page the test was on.")
    best: list[tuple[float, dict, str]] = []
    errors = []
    for url in urls:
        data = inspector.inspect_data(project, url, login=element["page"] != "LoginPage")
        if data.get("error"):
            errors.append(f"{url}: {data['error']}")
        for cand in data.get("elements") or []:
            if _still_works(element, cand):
                return Suggestion(ok=False, message=(
                    f"{use} ({element['strategy']}={element['value']!r}) still matches one element on {url}. "
                    "The locator is fine there: the test probably wasn't on that page yet (add a waitForPage) "
                    "or the element appears later. See the explanation."))
            best.append((score(element, cand), cand, url))
    best.sort(key=lambda b: -b[0])
    top = [f"{s:>5}  {repo_entry(c)[0]}={repo_entry(c)[1]!r}  ({c.get('tag')}, {c.get('text') or c.get('label') or ''}) on {u}"
           for s, c, u in best[:3]]
    if not best or best[0][0] < MIN_SCORE or (len(best) > 1 and best[0][0] - best[1][0] < MIN_MARGIN):
        extra = f" Problems opening pages: {'; '.join(errors)}." if errors else ""
        return Suggestion(ok=False, candidates=top, message=(
            f"No confident replacement for {use} ({element['strategy']}={element['value']!r}).{extra} "
            "Closest elements on the page:\n" + "\n".join(top or ["(none)"])))
    s, cand, url = best[0]
    strategy, value = repo_entry(cand)
    fx = _propose(project, element, strategy, value, o.title,
                  f"{use} no longer matches anything on {url}; the {cand.get('tag')} "
                  f"{(cand.get('text') or cand.get('label') or '')!r} now has {strategy}={value!r} "
                  f"(suggested without AI, match score {s}).")
    return Suggestion(ok=True, fix=fx, candidates=top, message=fx["reason"])


def _propose(project: Project, element: dict, strategy: str, value: str, test: str, reason: str) -> dict:
    """The JSON change for one element, as a proposed fix: the element's block, with the new locator."""
    rel = element["file"]
    text = project.path(rel).read_text(encoding="utf-8")
    m = re.search(rf'^([ \t]*)"{re.escape(element["name"])}"\s*:\s*\{{', text, re.M)
    if not m:
        raise ProjectError(f"Couldn't find {element['name']} in {rel}.")
    depth, i = 0, text.index("{", m.start())
    for j in range(i, len(text)):
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        if depth == 0:
            break
    old = text[m.start():j + 1]
    new = re.sub(r'("strategy"\s*:\s*)"[^"]*"', lambda x: x.group(1) + json.dumps(strategy), old, count=1)
    new = re.sub(r'("value"\s*:\s*)"(?:[^"\\]|\\.)*"', lambda x: x.group(1) + json.dumps(value), new, count=1)
    if strategy != "role":
        new = re.sub(r'\n[ \t]*"role"\s*:\s*"[^"]*",?', "", new)
    return fixes.propose_fix(project, rel, old, new, reason, test=test)
