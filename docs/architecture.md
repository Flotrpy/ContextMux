# Architecture

```
src/contextmux/
  text.py        tokens, token estimates, entities, owner and topic-shift cues (no model)
  embed.py       hashing embedder (default) and optional sentence-transformers embedder
  store.py       one SQLite file: messages (+FTS5), threads, pins, notes (+FTS5), entity graph
  router.py      picks a thread for each message or starts a new one
  cards.py       thread card updates: rules, optional helper model, or explicit patches
  context.py     packs pins, map, card, recent and searched messages, notes into a budget
  archive.py     turns a thread into notes linked by entities
  retrieve.py    FTS5 + vectors + graph walk, reciprocal rank fusion, owner filter
  keeper.py      the public Keeper class tying it together
  session.py     project (space) and session detection shared by hooks, MCP and CLI
  claude/        Claude Code hook handlers and the settings installer
  mcp_server.py  MCP server (works with MCP Python SDK 1.x and 2.x)
  server.py      OpenAI-compatible proxy (FastAPI)
  cli.py         command line
bench/tanglebench/  benchmark generator, runner, report
```

## Data model

- `messages`: id, `mid` (M-0001, stable within a conversation), conversation, space,
  thread, role, speaker, text, time, vector.
- `threads`: the card fields plus a centroid vector and message count.
- `pins`: text that is never dropped; per conversation or project-wide.
- `notes`: long-term notes (summary, decision, fact, question, note) with owner, entities
  and the message ids they came from.
- `entities` and `note_entities`: the graph. Two notes are related when they share an
  entity; a graph walk is one or two joins.

## Routing score

For each open thread: `0.5 * cos(message, centroid) + 0.5 * max cos(message, recent)`,
plus a small bonus for shared entities and title words, minus a large penalty when the
message names (or says "my" for) a different owner than the card's, plus a small bonus for
the last thread. A clear best match joins; below `new_threshold` starts a new thread; in
between, a helper model breaks the tie if configured, otherwise the best match wins unless
the message signals a topic change. Short follow-ups stay in the last thread. A newly named
owner starts a thread.

## Context budget order

1. Pinned items (always, even past the budget)
2. Thread map and active card
3. Newest messages of the active thread (up to 60% of what is left when there is more to add)
4. Older messages of the active thread found by keyword + vector search
5. Long-term notes from other threads, filtered by owner
