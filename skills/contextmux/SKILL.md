---
name: contextmux
description: Use the ContextMux memory tools in long or multi-topic sessions. Use when the user returns to an earlier topic, asks what was decided before or in an earlier session, works on several projects or people's projects at once, says "remember this" or "don't forget", or when a [ContextMux] note appears in context.
---

# ContextMux

ContextMux files every user prompt into a topic thread. Each thread has a card: title,
owner, goal, status, decisions, open questions. Finished or idle threads become long-term
notes for future sessions in this project. Everything is stored locally in SQLite.

When a `[ContextMux]` block appears in context, it tells you which thread the prompt was
filed under, a one-line map of the other threads, and any notes recalled from earlier work.

## Rules

- Answer about the ACTIVE thread. Facts, decisions and owners from other threads belong to
  those threads. If two threads look alike (for example two apps owned by different people),
  check the owner on the card before answering.
- Before saying you don't know what was decided earlier, call `recall`.
- When the user makes a decision ("let's use X", "we'll go with Y"), add it to the active
  thread with `update_thread` (`add_decisions`). Keep each decision short and exact.
- If a thread title or owner on the card is wrong, fix it with `update_thread`.
- When the user says something must always hold ("always use uv", "never push to main"),
  `pin` it; use `project_wide: true` if it applies beyond this session.
- When a topic is clearly finished, offer to `close_thread` so it is archived.
- If routing put a prompt in the wrong thread, say so briefly and fix the card; do not
  argue with the user's framing.

## Tools (MCP server `contextmux`)

| Tool | Use |
|---|---|
| `list_threads` | the thread map (add `all_sessions` for earlier sessions) |
| `get_thread` | one card plus recent messages with ids like M-0042 |
| `recall` | search long-term notes; pass `owner` to keep people's projects apart |
| `search_messages` | keyword search in this session's messages |
| `update_thread` | record decisions, open questions, title, owner, goal, status |
| `remember` | save a lasting note (decision, fact, note) |
| `pin` / `list_pins` / `unpin` | items that are never dropped, even after /compact |
| `close_thread` | mark done and archive into notes |
