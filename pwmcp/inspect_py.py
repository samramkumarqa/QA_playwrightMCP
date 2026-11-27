"""inspect_page for projects without Node.js (Selenium): open a page with Python Playwright and list its
elements as object-repository locators (strategy + value), checked for uniqueness on the live page.

Logs in with the project's own LoginPage object repository and .env. Credentials stay in this
process; they are never returned to the AI.
"""

from __future__ import annotations

import re

from .project import Project, ProjectError

SCAN = """(attr) => {
  const sel = 'a,button,input,select,textarea,[role=button],[role=link],[role=tab],[role=checkbox],' +
    `h1,h2,h3,[${attr}],[data-testid],[data-test],[data-qa],[data-cy]`;
  const seen = new Set(); const items = [];
  for (const el of document.querySelectorAll(sel)) {
    if (seen.has(el)) continue; seen.add(el);
    const r = el.getBoundingClientRect(); const st = getComputedStyle(el);
    const visible = r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
    const text = (el.innerText || el.value || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
    const label = el.getAttribute('aria-label') || (el.labels && el.labels[0] && el.labels[0].innerText.trim()) || '';
    items.push({tag: el.tagName.toLowerCase(), type: el.getAttribute('type') || '', text, label,
      placeholder: el.getAttribute('placeholder') || '', testId: el.getAttribute(attr) || '', id: el.id || '', visible});
    if (items.length >= 150) break;
  }
  return items;
}"""


def read_env(project: Project) -> dict[str, str]:
    """KEY=VALUE pairs from the project's .env (the server reads it; the AI never sees it)."""
    out = {}
    f = project.root / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*([A-Za-z_]\w*)\s*=\s*(.*?)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def read_properties(project: Project) -> dict[str, str]:
    out = {}
    f = project.root / "src/test/resources/config.properties"
    if f.exists():
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*([\w.]+)\s*[=:]\s*(.*?)\s*$", line)
            if m and not line.lstrip().startswith(("#", "!")):
                out[m.group(1)] = m.group(2)
    return out


def _locate(page, e: dict):
    s, v = e.get("strategy"), e.get("value", "")
    if s == "testId":
        return page.get_by_test_id(v)
    if s == "role":
        return page.get_by_role(e.get("role", "button"), name=v, exact=True)
    if s == "label":
        return page.get_by_label(v, exact=True)
    if s == "placeholder":
        return page.get_by_placeholder(v, exact=True)
    if s == "text":
        return page.get_by_text(v, exact=True)
    return page.locator(v)


def _login_parts(project: Project) -> tuple[dict | None, dict | None, dict | None]:
    els = project.repository().get("LoginPage", {}).get("elements", {})

    def pick(*words, kind=""):
        for name, e in els.items():
            hay = f"{name} {e.get('description', '')}".lower()
            if any(w in hay for w in words) and (not kind or e.get("kind") == kind):
                return e
        return None

    return pick("user", "email", "login id"), pick("password"), pick("login", "sign in", "submit", kind="button")


def inspect_page(project: Project, url_path: str = "/", login: bool = True, timeout_ms: int = 30000) -> dict:
    try:
        from playwright.sync_api import Error as PWError
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ProjectError("inspect_page needs Python Playwright: run `pip install playwright` and "
                           "`python -m playwright install chromium` in the fixer's virtual environment.")
    env, props = read_env(project), read_properties(project)
    base = env.get("BASE_URL") or props.get("baseUrl", "")
    if not base:
        raise ProjectError("No BASE_URL: create .env from .env.example and set BASE_URL.")
    attr = props.get("testIdAttribute", "data-testid")
    out: dict = {"requested": url_path, "testIdAttribute": attr, "loggedIn": False}
    with sync_playwright() as pw:
        pw.selectors.set_test_id_attribute(attr)
        try:
            browser = pw.chromium.launch()
        except PWError as exc:
            if "Executable doesn't exist" in str(exc):
                raise ProjectError("Playwright's browser isn't installed for the fixer: run "
                                   "`python -m playwright install chromium` in its virtual environment.")
            raise
        page = browser.new_page(base_url=base)
        page.set_default_timeout(timeout_ms)
        try:
            if login:
                user, pwd, button = _login_parts(project)
                login_url = project.repository().get("LoginPage", {}).get("url", "/")
                if user and pwd and button and env.get("APP_USERNAME") and env.get("APP_PASSWORD"):
                    page.goto(login_url)
                    _locate(page, user).fill(env["APP_USERNAME"])
                    _locate(page, pwd).fill(env["APP_PASSWORD"])
                    _locate(page, button).click()
                    page.wait_for_load_state("domcontentloaded")
                    out["loggedIn"] = True
                else:
                    out["error"] = ("Didn't log in: LoginPage has no username/password/login button in its object "
                                    "repository, or .env has no APP_USERNAME / APP_PASSWORD.")
            page.goto(url_path or "/")
            page.wait_for_load_state("domcontentloaded")
            out["url"], out["title"] = page.url, page.title()
            elements = []
            for e in page.evaluate(SCAN, attr):
                if e["testId"]:
                    loc, rep = page.get_by_test_id(e["testId"]), {"strategy": "testId", "value": e["testId"]}
                elif e["id"]:
                    loc, rep = page.locator(f'[id="{e["id"]}"]'), {"strategy": "css", "value": f"#{e['id']}"}
                elif e["label"]:
                    loc, rep = page.get_by_label(e["label"], exact=True), {"strategy": "label", "value": e["label"]}
                elif e["placeholder"]:
                    loc = page.get_by_placeholder(e["placeholder"], exact=True)
                    rep = {"strategy": "placeholder", "value": e["placeholder"]}
                elif e["text"]:
                    loc, rep = page.get_by_text(e["text"], exact=True), {"strategy": "text", "value": e["text"]}
                else:
                    continue
                count = loc.count()
                elements.append({**e, "locator": f'"strategy": "{rep["strategy"]}", "value": "{rep["value"]}"',
                                 "unique": count == 1, "matches": count})
            out["elements"] = elements
        except PWError as exc:
            out["error"] = str(exc).splitlines()[0]
            out["url"] = page.url
        finally:
            browser.close()
    return out
