---
description: Pin something so it is never dropped from context, even after /compact
argument-hint: "<text> | M-0042 | --project <text>"
---
Pin this with the ContextMux MCP tool `pin`: $ARGUMENTS
If the argument is a message id like M-0042, pass it as `message_id`. If it starts with `--project`, set `project_wide` to true so it also appears in future sessions. If no argument was given, pin the most important instruction from the user's last message. Confirm in one line.
