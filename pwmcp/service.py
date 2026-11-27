"""What the MCP tools and the command line share: one place for each user-facing answer."""

from __future__ import annotations

from . import memory, runner, triage
from .project import Project


def explain(project: Project, test: str = "") -> str:
    """Why a test failed in the last run, with its cause type and what memory knows about it."""
    o = runner.find_outcome(runner.last_outcomes(project), test)
    text = runner.failure_details(project, o)
    if not o.failed:
        return text
    category, signature = triage.classify(project, o)
    memory.remember_diagnosis(project, o.title, category, signature, o.error)
    values = [str(e.get("value", "")) for page in project.repository().values()
              for e in page.get("elements", {}).values() if str(e.get("value", "")) in o.error]
    files = [f for f, _ in o.frames] + [x["file"] for x in project.elements_matching(o.error)]
    mem = memory.related(project, o.title, files=files, values=values, signature=signature)
    text += f"\n\nCAUSE TYPE: {category} ({triage.CATEGORIES[category]})"
    text += "\n\nMEMORY (earlier fixes, flaky history, notes):\n" + (
        "\n".join(f"- {m}" for m in mem) if mem else "- nothing recorded for this test or element yet")
    return text
