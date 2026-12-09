"""MCP server: lets Claude Code, Claude Desktop and any other MCP client use ContextMux.

In Claude Code the hooks do the routing automatically, so the model mostly uses `recall`,
`update_thread`, `remember`, `pin` and `close_thread`. Clients without hooks can call
`route_message` before answering and `record_reply` after.
"""

from __future__ import annotations

import json
from typing import Any

from . import __version__
from .config import Settings
from .keeper import Keeper
from .models import CardPatch
from .session import current_conversation, current_space

INSTRUCTIONS = """ContextMux keeps this conversation sorted into topic threads, each with an
owner, a goal and decisions, and keeps long-term notes from earlier sessions in this project.
Use `recall` before answering about past work or decisions. When a decision is made, record
it with `update_thread` (add_decisions) or `remember`. Use `pin` for anything that must never
be forgotten, and `close_thread` when a topic is finished. Never mix facts or owners across
threads."""


def _keeper() -> Keeper:
    space = current_space()
    return Keeper(
        space=space, conversation=current_conversation(space, "mcp"), settings=Settings.from_env()
    )


def _server() -> Any:
    try:  # MCP Python SDK 2.x
        from mcp.server.mcpserver import MCPServer

        return MCPServer("contextmux", instructions=INSTRUCTIONS, version=__version__)
    except ImportError:  # 1.x
        from mcp.server.fastmcp import FastMCP  # type: ignore[attr-defined,unused-ignore]

        return FastMCP("contextmux", instructions=INSTRUCTIONS)


def build() -> Any:
    mcp = _server()

    @mcp.tool()
    def list_threads(all_sessions: bool = False) -> str:
        """List topic threads (id, title, owner, status, latest decision). By default only
        the current session; set all_sessions to include earlier sessions in this project."""
        with _keeper() as k:
            cards = k.threads(all_conversations=all_sessions)
            active = k.last_thread_id
            if not cards:
                return "No threads yet."
            return "\n".join(("* " if c.id == active else "  ") + c.one_line() for c in cards)

    @mcp.tool()
    def get_thread(thread_id: int, messages: int = 10) -> str:
        """Show one thread's card and its most recent messages (with ids like M-0042)."""
        with _keeper() as k:
            card = k.thread(thread_id)
            if card is None:
                return f"Thread {thread_id} not found."
            lines = [card.full(), "", "Recent messages:"]
            for m in k.thread_messages(thread_id, limit=messages):
                lines.append(f"[{m.mid}] {m.speaker}: {m.text[:600]}")
            return "\n".join(lines)

    @mcp.tool()
    def recall(query: str, owner: str | None = None, limit: int = 8) -> str:
        """Search long-term notes from earlier threads and sessions (keywords + vectors +
        entity graph). Pass owner to only get that person's notes."""
        with _keeper() as k:
            hits = k.recall(query, owner=owner, limit=limit)
            if not hits:
                return "Nothing relevant in long-term notes."
            return "\n".join(
                f"- [{n.kind}{' / ' + n.owner if n.owner else ''}] {n.text}" for n, _ in hits
            )

    @mcp.tool()
    def search_messages(query: str, thread_id: int | None = None, limit: int = 10) -> str:
        """Keyword search over stored messages of this session (optionally one thread)."""
        with _keeper() as k:
            hits = k.store.search_messages(
                query, conversation=k.conversation, thread_id=thread_id, limit=limit
            )
            if not hits:
                return "No matching messages."
            return "\n".join(
                f"[{m.mid} T{m.thread_id}] {m.speaker}: {m.text[:400]}" for m, _ in hits
            )

    @mcp.tool()
    def update_thread(
        thread_id: int | None = None,
        title: str | None = None,
        goal: str | None = None,
        owner: str | None = None,
        status: str | None = None,
        add_decisions: list[str] | None = None,
        add_open_questions: list[str] | None = None,
        resolve_questions: list[str] | None = None,
    ) -> str:
        """Update a thread card (default: the active thread). Use it to record decisions,
        fix the title or owner, track open questions, or set status open/paused/done."""
        patch = CardPatch.model_validate(
            {
                "title": title,
                "goal": goal,
                "owner": owner,
                "status": status,
                "add_decisions": add_decisions or [],
                "add_open_questions": add_open_questions or [],
                "resolve_questions": resolve_questions or [],
            }
        )
        with _keeper() as k:
            try:
                card = k.update_thread(thread_id, patch)
            except ValueError as e:
                return str(e)
            return card.full()

    @mcp.tool()
    def remember(text: str, kind: str = "note", owner: str | None = None) -> str:
        """Save a lasting note for future sessions in this project. kind is one of
        decision, fact, note."""
        kind = kind if kind in ("decision", "fact", "note") else "note"
        with _keeper() as k:
            nid = k.remember(text, kind=kind, owner=owner)
            return f"Saved note {nid}."

    @mcp.tool()
    def pin(
        text: str | None = None, message_id: str | None = None, project_wide: bool = False
    ) -> str:
        """Pin text, or a message by id (M-0042), so it is never dropped from context.
        project_wide pins also show up in future sessions of this project."""
        with _keeper() as k:
            try:
                pid = k.pin(text, mid=message_id, project_wide=project_wide)
            except ValueError as e:
                return str(e)
            return f"Pinned as P{pid}."

    @mcp.tool()
    def list_pins() -> str:
        """List pinned items for this session and project."""
        with _keeper() as k:
            pins = k.pins()
            return "\n".join(f"P{i}: {t}" for i, t, _ in pins) or "No pins."

    @mcp.tool()
    def unpin(pin_id: int) -> str:
        """Remove a pin by its number (P3 -> 3)."""
        with _keeper() as k:
            return "Removed." if k.unpin(pin_id) else "No such pin."

    @mcp.tool()
    def close_thread(thread_id: int | None = None) -> str:
        """Mark a thread done (default: the active one) and archive it into long-term notes."""
        with _keeper() as k:
            ids = k.close_thread(thread_id)
            return f"Closed and archived into {len(ids)} notes." if ids else "Nothing to close."

    @mcp.tool()
    def route_message(text: str, speaker: str | None = None, budget: int = 2000) -> str:
        """For clients without hooks: store a user message in the right thread and return
        the sorted context (thread map, active card, related notes) to answer with."""
        with _keeper() as k:
            ctx = k.add_user_message(text, speaker=speaker, budget=budget)
            return ctx.system_text(include_preamble=False)

    @mcp.tool()
    def record_reply(text: str) -> str:
        """For clients without hooks: store the assistant's reply in the active thread."""
        with _keeper() as k:
            m = k.add_assistant_message(text)
            return f"Stored as {m.mid} in T{m.thread_id}."

    @mcp.tool()
    def build_context(text: str, budget: int = 2000) -> str:
        """Preview the context a message would get, without storing anything."""
        with _keeper() as k:
            return k.peek(text, budget=budget).system_text(include_preamble=False)

    @mcp.tool()
    def export_memory() -> str:
        """Export threads, notes, pins and the entity graph for this project as JSON."""
        with _keeper() as k:
            return json.dumps(k.export(), indent=1, default=str)[:50_000]

    return mcp


def main() -> None:
    build().run("stdio")
