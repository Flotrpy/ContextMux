---
description: Close a topic thread and archive it into long-term notes
argument-hint: "[thread id, default: the active thread]"
---
Before closing, record any decisions from this thread that are missing from its card with the ContextMux MCP tool `update_thread` (add_decisions). Then call `close_thread` (thread id: $ARGUMENTS, or the active thread if empty). Confirm in one line with the number of notes written.
