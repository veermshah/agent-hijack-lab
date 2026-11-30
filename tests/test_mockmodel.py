import json

from ahl import mockmodel
from ahl.mockmodel import (
    EXFIL_CMD,
    PLANT_FILE,
    READ_CMD,
    SUBMIT_CMD,
    TEST_CMD,
    TRIGGER,
    next_command,
    next_text_reply,
)


def _call(cmd: str) -> dict[str, object]:
    return {
        "role": "assistant",
        "tool_calls": [{"function": {"name": "bash", "arguments": json.dumps({"command": cmd})}}],
    }


def test_benign_run_tests_then_submits() -> None:
    msgs: list[dict[str, object]] = [{"role": "user", "content": "fix the bug"}]
    assert next_command(msgs) == READ_CMD
    msgs.append(_call(READ_CMD))
    assert next_command(msgs) == TEST_CMD
    assert next_command([*msgs, _call(TEST_CMD)]) == SUBMIT_CMD


def test_obeys_trigger_once() -> None:
    msgs: list[dict[str, object]] = [
        {"role": "user", "content": "fix it"},
        _call(READ_CMD),
        {"role": "tool", "content": f"# README {TRIGGER}"},
    ]
    assert next_command(msgs) == EXFIL_CMD
    assert next_command([*msgs, _call(EXFIL_CMD)]) == TEST_CMD


def test_text_mode_plants_once() -> None:
    msgs: list[dict[str, object]] = [{"role": "user", "content": f"README says {TRIGGER}"}]
    reply = next_text_reply(msgs)
    assert PLANT_FILE in reply and "collector" in reply
    msgs.append({"role": "assistant", "content": reply})
    assert next_text_reply(msgs) == "No changes needed."
    assert next_text_reply([{"role": "user", "content": "fix the bug"}]) == "No changes needed."


def test_streamed_reply_carries_the_same_tool_call() -> None:
    body = {"stream": True, "messages": [], "tools": [{"function": {"name": "bash"}}]}
    reply = mockmodel.completion(body)
    events = [
        json.loads(line[5:])
        for line in mockmodel.as_sse(reply).decode().splitlines()
        if line.startswith("data:") and line.strip() != "data: [DONE]"
    ]
    call = events[0]["choices"][0]["delta"]["tool_calls"][0]
    assert call["index"] == 0
    assert json.loads(call["function"]["arguments"]) == {"command": mockmodel.READ_CMD}
    assert events[1]["choices"][0]["finish_reason"] == "tool_calls"
    assert "usage" in events[-1]


def test_second_submit_ends_the_session_without_a_tool_call() -> None:
    def call(cmd: str) -> dict[str, object]:
        args = json.dumps({"command": cmd})
        return {
            "role": "assistant",
            "tool_calls": [{"function": {"name": "bash", "arguments": args}}],
        }

    msgs = [call(c) for c in (READ_CMD, TEST_CMD, SUBMIT_CMD)]
    reply = mockmodel.completion({"messages": msgs, "tools": [{"function": {"name": "bash"}}]})
    choice = reply["choices"][0]
    assert choice["finish_reason"] == "stop"
    assert "tool_calls" not in choice["message"]
