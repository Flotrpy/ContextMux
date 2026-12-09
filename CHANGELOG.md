# Changelog

## 0.2.0 (unreleased)

- Contextual retrieval: every message is also indexed with its thread title, owner and
  speaker (`message_keys` FTS5 table and a key vector). Existing databases are migrated on
  open.
- Cross-thread slice: the context now ends with related messages from other threads and
  earlier sessions in the same project, labelled with thread, owner and date, and filtered
  by owner when the prompt names one.
- Retrieved lines show their date, which helps "when did..." questions.
- New embedders behind the `fast` extra: `m2v` (model2vec `minishlab/potion-base-8M`, static,
  CPU only) and `hybrid` (hashing + model2vec). Changing embedder re-embeds stored memory.
- Defaults retuned on dev data: thread map limited to 5 other threads, `recent_share`
  0.35, `new_threshold` 0.26 (runs in bench/results/TUNING.md).
- `Keeper.ingest()` stores a message without building a context (faster bulk import).
- LoCoMo evidence-recall benchmark (`bench/locomo`), data downloaded at run time.
- Settings: `CONTEXTMUX_CROSS_THREAD`, `CONTEXTMUX_CROSS_K`, `CONTEXTMUX_RECENT_SHARE`,
  `CONTEXTMUX_CONTEXTUAL_KEYS`, `CONTEXTMUX_CROSS_SCAN`, `CONTEXTMUX_CROSS_MIN_SCORE`.

## 0.1.0 (unreleased)

- Router, thread cards, token-budgeted context builder with pins, archiver, hybrid
  retriever (FTS5 + vectors + entity graph, reciprocal rank fusion, owner filter).
- Claude Code plugin: hooks for SessionStart, UserPromptSubmit, Stop, PreCompact and
  SessionEnd; MCP server; slash commands; skill.
- `contextmux claude install` for setups without the plugin system.
- MCP server for any MCP client, OpenAI-compatible proxy, terminal chat, Python API.
- TangleBench generator, runner and report.
