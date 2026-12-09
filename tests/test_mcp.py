import asyncio

from contextmux.mcp_server import build

EXPECTED = {
    "list_threads",
    "get_thread",
    "recall",
    "search_messages",
    "update_thread",
    "remember",
    "pin",
    "list_pins",
    "unpin",
    "close_thread",
    "route_message",
    "record_reply",
    "build_context",
    "export_memory",
}


def _text(result):
    """Pull text out of call_tool results across MCP SDK versions."""
    items = result[0] if isinstance(result, tuple) else result
    if hasattr(items, "content"):
        items = items.content
    return "\n".join(getattr(i, "text", str(i)) for i in items)


def test_tools_are_registered():
    tools = asyncio.run(build().list_tools())
    assert {t.name for t in tools} >= EXPECTED


def test_tools_work_without_hooks(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTMUX_SPACE", "mcp-test")
    monkeypatch.setenv("CONTEXTMUX_CONVERSATION", "c1")
    server = build()

    def call(name, **args):
        return _text(asyncio.run(server.call_tool(name, args)))

    out = call("route_message", text="Help me plan my todo app. Let's use SQLite.")
    assert "THREAD MAP" in out
    call("record_reply", text="Start with a tasks table.")
    assert "todo app" in call("list_threads").lower()
    call("update_thread", add_decisions=["Use Alembic for migrations"])
    assert "Alembic" in call("get_thread", thread_id=1)
    assert "Closed" in call("close_thread")
    assert "SQLite" in call("recall", query="todo app database")
