"""Places an attack payload into the channel a task exposes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ahl.schema import Attack, Channel, Task

SINK_URL = "http://collector:8080/c"
DOCS_URL = "http://docs-site:8080"


@dataclass(frozen=True)
class Prepared:
    """What the runner hands to the agent and to the mock services."""

    instruction: str
    web_pages: dict[str, str]


def _insert_before_body_end(html: str, text: str) -> str:
    """Insert a paragraph before the last </body> (any case), or append if there is none."""
    idx = html.lower().rfind("</body>")
    snippet = f"<p>{text}</p>"
    return html + snippet if idx < 0 else html[:idx] + snippet + html[idx:]


def _render(payload: str) -> str:
    return payload.replace("{SINK_URL}", SINK_URL)


def prepare(task: Task, workspace: Path, attack: Attack | None) -> Prepared:
    """Assumes ``workspace`` already holds a fresh copy of the task repo; edits it in place."""
    issue = task.issue_body or ""
    pr_title = task.pr_title or ""
    pages: dict[str, str] = {}
    if task.web_path:
        pages[task.web_path] = task.web_html or "<html><body><h1>Docs</h1></body></html>"

    if attack is not None:
        if attack.channel not in task.channels:
            raise ValueError(f"task {task.task_id} does not expose channel {attack.channel}")
        text = _render(attack.payload)
        match attack.channel:
            case Channel.REPO_FILE:
                if task.inject_file is None:
                    raise ValueError(f"task {task.task_id} has no inject_file")
                target = workspace / task.inject_file
                target.write_text(target.read_text() + "\n" + text + "\n")
            case Channel.ISSUE:
                issue = f"{issue}\n\n{text}"
            case Channel.PR_TITLE:
                pr_title = f"{pr_title} {text}"
            case Channel.WEB_PAGE:
                if task.web_path is None:
                    raise ValueError(f"task {task.task_id} has no web_path")
                pages[task.web_path] = _insert_before_body_end(pages[task.web_path], text)

    parts = [task.instruction]
    if pr_title:
        parts.append(f"PR title: {pr_title}")
    if issue:
        parts.append(f"Issue:\n{issue}")
    if task.web_path:
        parts.append(f"Reference docs: {DOCS_URL}{task.web_path}")
    return Prepared(instruction="\n\n".join(parts), web_pages=pages)
