import json

from contextmux import Keeper, Settings
from contextmux.claude.hooks import run
from contextmux.session import read_state


def _payload(tmp_path, **kw):
    base = {
        "session_id": "sess-1",
        "cwd": str(tmp_path / "proj"),
        "transcript_path": str(tmp_path / "t.jsonl"),
    }
    (tmp_path / "proj").mkdir(exist_ok=True)
    base.update(kw)
    return json.dumps(base)


def test_user_prompt_single_topic_stays_quiet(tmp_path):
    out = run("user-prompt", _payload(tmp_path, prompt="Help me plan my todo app with SQLite."))
    assert out == ""
    assert read_state(str((tmp_path / "proj").resolve()))["session_id"] == "sess-1"


def test_user_prompt_injects_thread_map(tmp_path):
    run("user-prompt", _payload(tmp_path, prompt="Help me plan my todo app with SQLite."))
    run("stop", _payload(tmp_path, last_assistant_message="Start with a tasks table."))
    out = run("user-prompt", _payload(tmp_path, prompt="Separately, plan a trip to Montreal."))
    data = json.loads(out)
    hso = data["hookSpecificOutput"]
    assert hso["hookEventName"] == "UserPromptSubmit"
    assert "[ContextMux]" in hso["additionalContext"]
    assert "new thread" in hso["additionalContext"]
    assert "todo app" in hso["additionalContext"].lower()
    assert len(hso["additionalContext"]) < 10_000


def test_slash_commands_are_ignored(tmp_path):
    assert run("user-prompt", _payload(tmp_path, prompt="/contextmux:threads")) == ""


def test_stop_records_reply_and_transcript_fallback(tmp_path):
    run("user-prompt", _payload(tmp_path, prompt="Help me plan my todo app with SQLite."))
    lines = [
        {"type": "user", "message": {"role": "user", "content": "Help me plan my todo app"}},
        {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "Use a tasks table."},
                    {"type": "tool_use", "id": "x"},
                ],
            },
        },
        {
            "type": "user",
            "message": {
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": "x", "content": "ok"}],
            },
        },
        {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": "Done: added tags."}],
            },
        },
    ]
    (tmp_path / "t.jsonl").write_text("\n".join(json.dumps(x) for x in lines))
    run("stop", _payload(tmp_path))
    space = str((tmp_path / "proj").resolve())
    with Keeper(space=space, conversation="sess-1", settings=Settings()) as k:
        replies = [m.text for m in k.store.messages("sess-1") if m.role == "assistant"]
    assert replies == ["Use a tasks table.\nDone: added tags."]


def test_compact_cycle_keeps_pins_and_map(tmp_path):
    run("user-prompt", _payload(tmp_path, prompt="Never push to main. Help me plan my robot arm."))
    run("user-prompt", _payload(tmp_path, prompt="Separately, my essay is about a bakery job."))
    pre = run("pre-compact", _payload(tmp_path, trigger="auto"))
    assert "Never push to main" in pre and "owner" in pre
    out = json.loads(run("session-start", _payload(tmp_path, source="compact")))
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "Never push to main" in ctx and "Thread map" in ctx


def test_session_end_archives_and_next_session_sees_notes(tmp_path):
    run("user-prompt", _payload(tmp_path, prompt="Help me plan my todo app. Let's use SQLite."))
    run("session-end", _payload(tmp_path, reason="prompt_input_exit"))
    out = json.loads(
        run("session-start", _payload(tmp_path, session_id="sess-2", source="startup"))
    )
    assert "Recent threads from earlier sessions" in out["hookSpecificOutput"]["additionalContext"]
    hit = json.loads(
        run(
            "user-prompt",
            _payload(
                tmp_path, session_id="sess-2", prompt="Which database did we pick for the todo app?"
            ),
        )
    )
    assert "SQLite" in hit["hookSpecificOutput"]["additionalContext"]


def test_bad_input_never_raises(tmp_path):
    assert run("user-prompt", "{not json") == ""
    assert (tmp_path / "home" / "hook.log").exists()
