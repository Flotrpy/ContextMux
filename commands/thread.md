---
description: Show one thread's card and recent messages, or fix its title, owner or goal
argument-hint: "<thread id> [title: ...] [owner: ...] [goal: ...]"
---
Arguments: $ARGUMENTS
If only a thread id is given, call the ContextMux MCP tool `get_thread` and show the card and the last few messages.
If `title:`, `owner:` or `goal:` values are given, call `update_thread` with them and show the updated card.
