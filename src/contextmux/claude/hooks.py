"""Claude Code hook handlers.

Each handler reads the hook's JSON input and returns what to print. They never raise: a
memory layer must never break the session it serves. Errors go to ~/.contextmux/hook.log.

  SessionStart      archive ended sessions; after /compact or resume, re-inject the thread
                    map, active card and pinned items so nothing important is lost
  UserPromptSubmit  route the prompt into a thread; add the thread map and recalled notes
  Stop              store Claude's reply in the active thread
  PreCompact        tell the compaction summary to keep threads, owners, decisions and pins
  SessionEnd        archive this session's threads into long-term notes
"""

from __future__ import annotations

import json
import time
import traceback
from pathlib import Path
from typing import Any

from ..config import Settings, default_home
from ..keeper import Keeper
from ..session import current_space, write_state

MAX_CONTEXT_CHARS = 6000  # Claude Code caps hook context at 10,000 characters
TAG = "[ContextMux]"


def _keeper(payload: dict[str, Any]) -> Keeper:
    space = current_space(payload.get("cwd"))
    session = str(payload.get("session_id") or "default")
    write_state(space, session)
    return Keeper(space=space, conversation=session, settings=Settings.from_env())


def _clip(text: str, limit: int = MAX_CONTEXT_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 20].rstrip() + "\n…(trimmed)"


def _context(event: str, text: str) -> dict[str, Any]:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": _clip(text)}}


def _project_pins(k: Keeper) -> list[str]:
    return [t for _, t, _ in k.store.pins(k.space, None) if t]


def session_start(payload: dict[str, Any]) -> dict[str, Any] | None:
    source = str(payload.get("source") or "startup")
    with _keeper(payload) as k:
        k.archive_stale_conversations()
        parts: list[str] = []
        if source in ("compact", "resume", "fork"):
            cards = k.threads()
            last = k.last_thread_id
            active = next((c for c in cards if c.id == last), None)
            pins = [t for _, t, _ in k.pins()]
            if pins:
                parts.append("Pinned (keep these in mind):\n" + "\n".join(f"- {p}" for p in pins))
            if cards:
                lines = [
                    ("ACTIVE  " if c.id == last else "other   ") + c.one_line()
                    for c in cards[: k.s.map_max_threads]
                ]
                parts.append("Thread map of this session:\n" + "\n".join(lines))
            if active is not None:
                parts.append("Active thread card:\n" + active.full())
        else:
            pins = _project_pins(k)
            if pins:
                parts.append("Project pins:\n" + "\n".join(f"- {p}" for p in pins))
            notes = [n for n in k.store.notes(k.space) if n.kind == "summary"][-5:]
            if notes:
                parts.append(
                    "Recent threads from earlier sessions:\n"
                    + "\n".join(f"- {n.text}" for n in reversed(notes))
                )
        if not parts:
            return None
        parts.append(
            "ContextMux tools (MCP server 'contextmux'): recall, list_threads, "
            "update_thread, remember, pin, close_thread."
        )
        return _context("SessionStart", f"{TAG} {source}\n\n" + "\n\n".join(parts))


def user_prompt(payload: dict[str, Any]) -> dict[str, Any] | None:
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt or prompt.startswith("/"):
        return None
    with _keeper(payload) as k:
        before = k.last_thread_id
        ctx = k.add_user_message(prompt, budget=k.s.hook_budget_tokens)
        route = k.last_route
        switched = route is not None and (route.created or route.thread_id != before)
        many = len(ctx.others) > 0
        if not (many or ctx.notes or ctx.older):
            return None  # one topic so far and nothing to recall: stay out of the way
        head = f"{TAG} This prompt was filed under T{ctx.active.id} ({ctx.active.title!r})"
        head += (
            ", a new thread."
            if route and route.created
            else (", switching threads." if switched else ".")
        )
        return _context("UserPromptSubmit", head + "\n\n" + ctx.to_hook_text())


def _last_assistant_from_transcript(path: str | None) -> str:
    """Fallback for older Claude Code versions without `last_assistant_message`."""
    if not path:
        return ""
    try:
        lines = Path(path).expanduser().read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    texts: list[str] = []
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        msg = entry.get("message") or {}
        role = entry.get("type") or msg.get("role")
        content = msg.get("content")
        if role == "user":
            is_prompt = isinstance(content, str) or any(
                isinstance(b, dict) and b.get("type") == "text" for b in content or []
            )
            if is_prompt and not entry.get("isMeta"):
                break
            continue
        if role == "assistant" and isinstance(content, list):
            for block in reversed(content):
                if isinstance(block, dict) and block.get("type") == "text":
                    texts.append(str(block.get("text", "")))
    return "\n".join(reversed(texts)).strip()


def stop(payload: dict[str, Any]) -> None:
    text = payload.get("last_assistant_message")
    if isinstance(text, dict):  # tolerate a message object instead of a string
        text = " ".join(
            str(b.get("text", "")) for b in text.get("content", []) if isinstance(b, dict)
        )
    text = str(text or "") or _last_assistant_from_transcript(payload.get("transcript_path"))
    if not text.strip():
        return None
    with _keeper(payload) as k:
        if k.last_thread_id is not None:
            k.add_assistant_message(text.strip()[:4000])
    return None


def pre_compact(payload: dict[str, Any]) -> str | None:
    with _keeper(payload) as k:
        cards = k.threads()
        pins = [t for _, t, _ in k.pins()]
        if not cards and not pins:
            return None
        lines = [
            "When you summarize this conversation, keep these ContextMux records "
            "intact: every thread with its owner, status and decisions, and every "
            "pinned item, word for word. Do not merge facts across threads."
        ]
        if pins:
            lines.append("Pinned:\n" + "\n".join(f"- {p}" for p in pins))
        for c in cards[: k.s.map_max_threads]:
            lines.append(c.full())
        return _clip("\n\n".join(lines), 9000)


def session_end(payload: dict[str, Any]) -> None:
    with _keeper(payload) as k:
        k.archive_conversation()
    return None


HANDLERS = {
    "session-start": session_start,
    "user-prompt": user_prompt,
    "stop": stop,
    "pre-compact": pre_compact,
    "session-end": session_end,
}


def run(event: str, raw: str) -> str:
    """Entry point used by `contextmux hook <event>`. Returns text for stdout."""
    try:
        payload = json.loads(raw) if raw.strip() else {}
        out = HANDLERS[event](payload)
    except Exception:  # never break the user's session
        log = default_home() / "hook.log"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a", encoding="utf-8") as f:
                f.write(f"--- {time.ctime()} {event}\n{traceback.format_exc()}\n")
        except OSError:
            pass
        return ""
    if out is None:
        return ""
    return out if isinstance(out, str) else json.dumps(out)
