# Design decisions

Choices made while building 0.1, and why. When a choice was unclear, the simpler option won.

## Scope

- **Lead with live topic routing; long-term notes support it.** Cross-session memory is a
  crowded field (Mem0, Zep, Letta, Mnemo). Sorting one live chat into interleaved topic
  threads with owners, before the model answers, is much less covered.
- **Claude Code is the first-class client.** It already holds the full transcript, so the
  hooks add only what it lacks: the thread map, the active card, recalled notes, and pins
  that survive `/compact`. Other clients get the same engine through MCP, an
  OpenAI-compatible proxy, or the Python API.

## Engine

- **Default embedder is a hashing embedder** (signed feature hashing over stemmed words,
  word pairs and character trigrams, 512 dims). Claude Code hooks start a new process per
  prompt; loading a neural model each time would add seconds. The hashing embedder is
  instant and deterministic. `sentence-transformers` is an optional extra.
- **No numpy, no NetworkX in the core.** Vectors are float32 blobs in SQLite; cosine runs in
  pure Python, which is fast enough for thousands of messages. The graph walk is one or two
  SQL joins over a note-entity table, so NetworkX was not needed.
- **No sqlite-vec yet.** Brute-force cosine over a project's notes is fast at this size.
  A `VectorStore` backend (sqlite-vec or Qdrant) is the planned path for large stores.
- **argparse instead of Typer** to keep hook start-up time and dependencies low.
- **Router signals:** centroid similarity, best match among recent messages, shared entities
  and title words, owner agreement, conversational stickiness, topic-shift and topic-return
  phrases. A newly named owner ("my friend Zayd is building...") always starts a thread.
- **Router thresholds were tuned on TangleBench seeds 100-104** and are reported on seeds
  0-9. A grid search over join/new thresholds, owner penalty and entity bonus moved routing
  F1 by less than 0.01, so the defaults are not sensitive.
- **Thread cards update by rules on every message** (decision phrases, questions, entities).
  An optional helper model (any OpenAI-compatible endpoint, Ollama by default) can refine
  cards every N messages and break routing ties. In Claude Code, Claude itself refines
  cards through `update_thread`, so no helper model is needed.
- **Pins:** the first user message of each conversation is pinned automatically. Pins can
  be per conversation or project-wide.
- **Spaces and conversations:** a space is a project (git root by default); a conversation
  is a chat or Claude Code session. Notes are per space; threads are per conversation.
- **Archiving** happens on close, after `idle_minutes` of quiet, at Claude Code
  `SessionEnd`, and, as a fallback for sessions that ended without it, at the next
  `SessionStart` in the same project.

## Claude Code integration

- Hooks run through `uv run --frozen --no-dev --project ${CLAUDE_PLUGIN_ROOT}`, so the
  plugin works straight from the repository without a PyPI release. The first
  `SessionStart` builds the environment (timeout 120 s); later hooks take about 0.2 s.
- `UserPromptSubmit` adds nothing while there is only one topic and nothing to recall.
- `PreCompact` output becomes instructions for the compaction summary; `SessionStart` with
  source `compact` re-injects the map, active card and pins.
- The MCP server does not know the session id, so hooks write a small state file per project
  (`~/.contextmux/state/`) that the MCP server and CLI read.
- Hooks never raise; errors go to `~/.contextmux/hook.log`.

## Open questions

- Should the default embedder become a small ONNX model once start-up cost is measured?
- Should twin projects with unnamed owners ask the user instead of guessing?
- How should notes decay or merge over months of use?
- Answer accuracy with real models on TangleBench (needs an LLM run; not done yet).
