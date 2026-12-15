# Changelog

## 0.3.0 (unreleased)

- `contextmux import FILE [--dry-run]` restores the notes and pins of a `contextmux export` into the
  current space, skipping duplicates, so memory can move between machines. Threads and messages
  are not restored (the export holds only thread cards).

- One ranked list replaces the fixed slices: keyword and vector search over the whole
  project (contextual keys), turns next to a hit share part of its score, messages by the
  one speaker a question names rank higher, and questions about decisions also rank the
  thread's decision messages.
- Local neural search by default when the `neural` extra is installed:
  `bge-base-en-v1.5` through fastembed / ONNX Runtime (no PyTorch, about 210 MB, downloaded
  once to `~/.contextmux/models`). Routing still uses the hashing embedder. Without the
  extra, everything works as before with the hashing embedder.
- The Claude Code plugin installs the `neural` extra. A background worker
  (`contextmux worker`, 127.0.0.1 only, per-worker token, exits after 30 idle minutes)
  keeps the model loaded, so hooks stay fast; hooks fall back to running on their own.
- Optional cross-encoder reranker (`CONTEXTMUX_RERANKER`), off by default.
- Search-key vectors are computed lazily in batches; models load once per process.
- More compact context: grouped thread headers and date lines, a shorter map and card under
  1,500 tokens, exact token accounting.
- Hook context lists cross-thread messages only from earlier sessions.
- Summary notes no longer count a message as "in context" that they only summarise.
- Benchmarks: `--retrieval` / `--reranker` options, vector baseline uses the same search
  embedder and query instruction, LoCoMo report at 1k-8k tokens, dev tuning log.
- New settings: `RETRIEVAL_EMBEDDER`, `RERANKER`, `RERANK_K`, `NEIGHBOR_WEIGHT`,
  `SPEAKER_BOOST`, `THREAD_WEIGHT`, `POOL_K`, `SHORT_BELOW`, `WORKER`,
  `WORKER_IDLE_MINUTES` (all prefixed `CONTEXTMUX_`).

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
