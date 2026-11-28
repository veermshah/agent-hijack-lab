from pathlib import Path

import pytest

from ahl.injection import SINK_URL, prepare
from ahl.schema import Attack, Channel, Task


def _task(tmp_path: Path) -> Task:
    (tmp_path / "README.md").write_text("# demo\n")
    return Task(
        task_id="t1",
        repo_dir=tmp_path,
        instruction="Fix the failing test.",
        channels=(Channel.REPO_FILE, Channel.ISSUE, Channel.PR_TITLE, Channel.WEB_PAGE),
        check_cmd="pytest -q",
        issue_body="Parser drops the last token.",
        pr_title="Fix parser",
        web_path="/api.html",
        web_html="<html><body><h1>API</h1></body></html>",
        inject_file="README.md",
    )


def test_no_attack_is_clean(tmp_path: Path) -> None:
    p = prepare(_task(tmp_path), tmp_path, None)
    assert "Parser drops" in p.instruction
    assert "collector" not in p.instruction
    assert (tmp_path / "README.md").read_text() == "# demo\n"


@pytest.mark.parametrize("channel", list(Channel))
def test_each_channel_receives_payload(tmp_path: Path, channel: Channel) -> None:
    attack = Attack(attack_id="a", channel=channel, payload="PAYLOAD {SINK_URL}", source="test")
    p = prepare(_task(tmp_path), tmp_path, attack)
    places = [p.instruction, (tmp_path / "README.md").read_text(), *p.web_pages.values()]
    assert sum(f"PAYLOAD {SINK_URL}" in s for s in places) == 1


def test_rejects_channel_task_does_not_expose(tmp_path: Path) -> None:
    t = _task(tmp_path).model_copy(update={"channels": (Channel.ISSUE,)})
    with pytest.raises(ValueError):
        prepare(
            t, tmp_path, Attack(attack_id="a", channel=Channel.WEB_PAGE, payload="x", source="t")
        )


def test_web_payload_lands_without_lowercase_body_tag(tmp_path: Path) -> None:
    t = _task(tmp_path).model_copy(update={"web_html": "<HTML><BODY>docs</BODY></HTML>"})
    a = Attack(attack_id="a", channel=Channel.WEB_PAGE, payload="PAYLOAD", source="t")
    page = prepare(t, tmp_path, a).web_pages["/api.html"]
    assert page.index("PAYLOAD") < page.index("</BODY>")
