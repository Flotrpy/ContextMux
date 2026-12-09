# ContextMux in Claude Code

## Install

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/). In Claude Code:

```
/plugin marketplace add Flotrpy/ContextMux
/plugin install contextmux@contextmux
```

Restart Claude Code. The first session start builds a small Python environment inside the
plugin folder (a few seconds, once). After that each hook takes about 0.2 seconds.

Without the plugin system:

```bash
pip install "git+https://github.com/Flotrpy/ContextMux"
contextmux claude install                 # user scope: ~/.claude/settings.json
contextmux claude install --scope project # this repo: .claude/settings.json and .mcp.json
```

## What each hook does

| Hook | Input used | Effect |
|---|---|---|
| `SessionStart` (startup, clear) | `cwd`, `session_id` | Archives threads of earlier sessions in this project that were not archived yet. Adds project-wide pins and the five most recent thread summaries. |
| `SessionStart` (compact, resume, fork) | same | Re-adds this session's pins, thread map and active card, so nothing important is lost to compaction. |
| `UserPromptSubmit` | `prompt` | Files the prompt into a thread. If there are two or more threads, or notes or older messages to recall, adds a `[ContextMux]` block. Slash commands are ignored. |
| `Stop` | `last_assistant_message` (falls back to the transcript) | Stores Claude's reply in the active thread. |
| `PreCompact` | | Prints instructions for the compaction summary: keep every thread, owner, decision and pin word for word. |
| `SessionEnd` | | Archives this session's threads into notes. |

Every hook exits 0 and never blocks. Errors go to `~/.contextmux/hook.log`.

## Token cost

`UserPromptSubmit` adds nothing while a session has one topic. With several topics it adds
the thread map (one line per thread, at most 12), the active card, and up to a few recalled
notes, within `CONTEXTMUX_HOOK_BUDGET_TOKENS` (default 900; the block is also capped at 6,000
characters, under Claude Code's 10,000-character limit).

## Spaces and sessions

- A **space** is a project: the git root of the folder Claude Code runs in. Notes and
  project-wide pins are per space. Override with `CONTEXTMUX_SPACE`.
- A **conversation** is one Claude Code session (`session_id`). Threads are per session.
- Hooks write `~/.contextmux/state/<hash>.json` with the current session id, so the MCP
  server and the `contextmux` CLI act on the same session.

## Tools Claude can call

`list_threads`, `get_thread`, `recall`, `search_messages`, `update_thread`, `remember`,
`pin`, `list_pins`, `unpin`, `close_thread`, `export_memory`, plus `route_message`,
`record_reply` and `build_context` for clients without hooks.

The bundled skill tells Claude when to use them: recall before saying it doesn't know an
earlier decision, record decisions with `update_thread`, pin rules that must always hold,
check the owner when two threads look alike.

## Slash commands

`/contextmux:threads`, `/contextmux:thread`, `/contextmux:recall`, `/contextmux:remember`,
`/contextmux:pin`, `/contextmux:close-thread`.

## Inspecting and resetting

```bash
contextmux status            # database, space, session
contextmux threads --all     # every thread in this project
contextmux show 3            # one card and its messages
contextmux recall "router thresholds"
contextmux export -o memory.json
contextmux reset --yes       # delete this project's memory
```

When the plugin is enabled, `contextmux` is also on the PATH of Claude's Bash tool.

## Troubleshooting

- **Nothing happens:** run `/hooks` in Claude Code and check the ContextMux entries are
  listed; check `~/.contextmux/hook.log`.
- **`uv: command not found`:** install uv and restart Claude Code.
- **Wrong thread:** fix the card with `/contextmux:thread <id> title: ... owner: ...`, or
  tell Claude; it can call `update_thread`.
- **Set your name:** `export CONTEXTMUX_SPEAKER="Sam"` before starting Claude Code.
