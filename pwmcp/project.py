"""Access to the test project the IDE has open: safe paths, files, and the object repository.

Two kinds of project are supported, both as the AI Automation Code Generator makes them:
- playwright: JavaScript, playwright.config.js, object-repository/*.json, pages/*.js
- selenium:   Java + TestNG + Maven, pom.xml, src/test/resources/object-repository/*.json,
              page classes with element-name constants (CartPage.CHECKOUT_BUTTON)
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

# Files the AI may never read or change: credentials and installed/generated code.
BLOCKED_PARTS = {"node_modules", ".git", ".pwmcp", "target"}
BLOCKED_NAMES = {".env"}


class ProjectError(Exception):
    """A problem the user (or the AI) can fix: the message says how."""


@dataclass
class Project:
    root: Path
    kind: str = "playwright"  # playwright | selenium

    @classmethod
    def locate(cls, project_dir: str = "") -> "Project":
        """Explicit argument, then PW_PROJECT_DIR, then the current directory."""
        raw = project_dir or os.getenv("PW_PROJECT_DIR", "") or os.getcwd()
        root = Path(raw).expanduser().resolve()
        if (root / "playwright.config.js").exists() or (root / "playwright.config.ts").exists():
            return cls(root, "playwright")
        pom = root / "pom.xml"
        if pom.exists() and "selenium" in pom.read_text(encoding="utf-8", errors="replace").lower():
            return cls(root, "selenium")
        raise ProjectError(
            f"{root} is not a Playwright project (no playwright.config.js) or a Selenium Maven project "
            "(no pom.xml with Selenium). Set PW_PROJECT_DIR in the MCP server settings to your project folder."
        )

    @property
    def is_selenium(self) -> bool:
        return self.kind == "selenium"

    @property
    def label(self) -> str:
        return "Selenium (Java + TestNG)" if self.is_selenium else "Playwright (JavaScript)"

    @property
    def repo_dir(self) -> Path:
        return self.root / ("src/test/resources/object-repository" if self.is_selenium else "object-repository")

    # ------------------------------------------------------------- paths

    def path(self, rel: str, must_exist: bool = True) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ProjectError(f"{rel} is outside the project folder")
        parts = set(p.relative_to(self.root).parts)
        if parts & BLOCKED_PARTS or p.name in BLOCKED_NAMES:
            raise ProjectError(f"{rel} is off limits (credentials or installed packages)")
        if must_exist and not p.is_file():
            raise ProjectError(f"{rel} does not exist in the project")
        return p

    def rel(self, p: str | Path) -> str:
        p = Path(p)
        try:
            return p.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(p)

    @property
    def state_dir(self) -> Path:
        d = self.root / ".pwmcp"
        d.mkdir(exist_ok=True)
        gi = d / ".gitignore"
        if not gi.exists():
            gi.write_text("*\n")
        return d

    # ------------------------------------------------------------- files

    def read(self, rel: str, start: int = 1, end: int = 0) -> str:
        lines = self.path(rel).read_text(encoding="utf-8").splitlines()
        end = end or len(lines)
        start = max(1, start)
        width = len(str(end))
        return "\n".join(f"{i:>{width}}  {lines[i - 1]}" for i in range(start, min(end, len(lines)) + 1))

    def list_files(self) -> list[str]:
        out = []
        for p in sorted(self.root.rglob("*")):
            if p.is_file():
                rel = p.relative_to(self.root)
                if set(rel.parts) & (BLOCKED_PARTS | {"test-results", "playwright-report", ".idea"}) or p.name in BLOCKED_NAMES:
                    continue
                out.append(rel.as_posix())
        return out

    def setup_problems(self) -> list[str]:
        """What stops the tests from running at all: the mistakes people actually hit."""
        problems = []
        if self.is_selenium:
            if not self.maven():
                problems.append("Maven isn't installed or not on the PATH: install it (macOS: `brew install maven`).")
            if not shutil.which("java"):
                problems.append("Java isn't installed: install a JDK 17 or newer (macOS: `brew install openjdk@17`).")
        elif not (self.root / "node_modules" / "@playwright" / "test").exists():
            problems.append("Dependencies aren't installed: run `npm install` in the project folder.")
        if (self.root / ".env.example").exists() and not (self.root / ".env").exists():
            problems.append(
                "There is no .env file: run `cp .env.example .env` and fill in BASE_URL, "
                "APP_USERNAME and APP_PASSWORD."
            )
        return problems

    # ------------------------------------------------------------- object repository

    def maven(self) -> str:
        """The Maven command: the project's wrapper if it has one, else mvn on the PATH."""
        for w in ("mvnw", "mvnw.cmd"):
            if (self.root / w).exists():
                return str(self.root / w)
        return shutil.which("mvn") or shutil.which("mvn.cmd") or ""

    def repository(self) -> dict[str, dict]:
        """{PageName: {"url": ..., "elements": {name: {...}}}} from the object repository's JSON files."""
        out = {}
        for f in sorted(self.repo_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            out[data.get("page", f.stem)] = data
        return out

    def find_elements(self, query: str, page: str = "", limit: int = 15) -> list[dict]:
        words = [w for w in re.split(r"[^a-z0-9]+", _split_camel(query).lower()) if w]
        hits = []
        for page_name, data in self.repository().items():
            if page and page.lower() not in page_name.lower():
                continue
            for name, e in data.get("elements", {}).items():
                hay = " ".join([_split_camel(name), e.get("value", ""), e.get("description", ""), e.get("kind", "")]).lower()
                score = sum(1 for w in words if w in hay)
                if score:
                    hits.append((score, page_name, name, e))
        hits.sort(key=lambda h: (-h[0], h[1], h[2]))
        return [{"use": self.use(p, n), "page": p, "file": self.repo_file(p), **e} for _, p, n, e in hits[:limit]]

    def repo_file(self, page: str) -> str:
        return self.rel(self.repo_dir / f"{page}.json")

    def use(self, page: str, name: str) -> str:
        """How code refers to an element: cartPage.checkoutButton (JS) or CartPage.CHECKOUT_BUTTON (Java)."""
        return f"{page}.{constant_name(name)}" if self.is_selenium else f"{fixture_name(page)}.{name}"

    def element(self, fixture: str, name: str) -> dict | None:
        """An element by fixture + name (cartPage, checkoutButton) or page class + constant
        (CartPage, CHECKOUT_BUTTON)."""
        page = fixture[:1].upper() + fixture[1:]
        elements = self.repository().get(page, {}).get("elements", {})
        if name not in elements and name.isupper():
            name = next((n for n in elements if constant_name(n) == name), name)
        e = elements.get(name)
        return {"page": page, "file": self.repo_file(page), "name": name, **e} if e else None

    def elements_matching(self, locator_text: str) -> list[dict]:
        """Repository elements whose locator value appears in an error message (a By or locator string)."""
        out = []
        for page, data in self.repository().items():
            for name, e in data.get("elements", {}).items():
                v = str(e.get("value", ""))
                if len(v) >= 3 and (f'"{v}"' in locator_text or f"'{v}'" in locator_text or f"={v}]" in locator_text):
                    out.append({"page": page, "file": self.repo_file(page), "name": name, **e})
        return out


def fixture_name(page_class: str) -> str:
    return page_class[:1].lower() + page_class[1:]


def constant_name(element: str) -> str:
    """checkoutButton -> CHECKOUT_BUTTON (the Java constant the Selenium page classes declare)."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", element).upper()


def _split_camel(s: str) -> str:
    return re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
