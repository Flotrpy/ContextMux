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

## v0.2: retrieval across threads and sessions

LoCoMo showed the main weakness of v0.1: it kept to the active thread, so answers that lived
in another thread or an earlier session were rarely in the context (0.105 evidence recall at
4,000 tokens on held-out conversations, against 0.596 for plain vector search). Changes,
each taken from published work and checked on dev data first:

- **Contextual keys.** Each message is indexed as
  `"{thread title} (owner {owner}) | {speaker}: {text}"`, following Anthropic's
  [contextual retrieval](https://www.anthropic.com/news/contextual-retrieval), which prepends
  chunk context before indexing. Here the context is the thread card, so no model is needed.
- **Key expansion and dates.** [LongMemEval](https://arxiv.org/abs/2410.10813) (Wu et al.,
  ICLR 2025) reports gains from expanding memory keys and from time-aware retrieval. Keys
  carry the speaker and owner, and every retrieved line now shows its date.
- **Cross-thread slice.** After the active thread and notes, the remaining budget is filled
  with related messages from other threads and earlier sessions (keyword + vector search,
  reciprocal rank fusion, owner filter), each labelled with its thread and owner so the
  model can still tell projects apart.
- **Optional static embedder.** [model2vec](https://github.com/MinishLab/model2vec)
  `minishlab/potion-base-8M` (30 MB, CPU only, no PyTorch) as `m2v`, and `hybrid` which
  concatenates it with the hashing vector. On dev data it helped plain vector search and
  LoCoMo recall at small budgets but lowered routing F1, so the default stays `hash`.
- **Budget split.** Thread map limited to 5 other threads, `recent_share` 0.35, new-thread
  threshold 0.26, chosen from 28 dev runs ([bench/results/TUNING.md](bench/results/TUNING.md)).
- **LoCoMo benchmark.** [LoCoMo](https://github.com/snap-research/locomo) (Maharana et al.,
  ACL 2024). The repository has no license file, so the data is downloaded at run time into
  `bench/data/` (gitignored) and never committed; only per-question scores are stored.
  Dev: sample indexes 0-1. Held out: 2-9.

Held-out results (hashing embedder, one run):

| | v0.1 | v0.2 |
|---|---:|---:|
| TangleBench evidence recall, 1k tokens | 0.787 | 0.863 |
| TangleBench owner questions, 1k tokens | 0.650 | 0.950 |
| TangleBench contamination, 1k tokens (lower is better) | 0.266 | 0.314 |
| TangleBench routing F1 | 0.870 | 0.885 |
| LoCoMo evidence recall, 1k / 2k / 4k tokens | 0.085 / 0.100 / 0.105 | 0.371 / 0.600 / 0.651 |
| Plain vector search on LoCoMo, same budgets | 0.429 / 0.509 / 0.596 | same |

What did not improve: contamination rose because the cross-thread slice adds other topics
on purpose; ContextMux still trails plain vector search on LoCoMo at 1,000 tokens. The
per-message times in the LoCoMo reports are not comparable between versions: the v0.1 run
also built a context for every message, because `ingest` did not exist yet.

## v0.3: one ranked search and a local neural model

Dev analysis showed two limits in v0.2: fixed slices (recent, thread, cross-thread) wasted
budget on the wrong slice, and the hashing embedder ranked indirect answers too low. Changes
(all tuned on dev data, [bench/results/TUNING.md](bench/results/TUNING.md)):

- One ranked list over the project instead of slices; no extra weight for the active
  thread (extra weight hurt both benchmarks on dev).
- Decision-aware ranking for "what did we decide" questions; named-speaker boost;
  neighbor expansion (the turns around a hit share its score), the largest of the ranking
  changes on LoCoMo dev (4k: 0.817 to 0.883 with bge-small); switching the search model from
  hashing to bge-small was a slightly larger step (0.730 to 0.804).
- Search embedder separate from the routing embedder. `bge-base-en-v1.5` through fastembed
  (ONNX Runtime, Apache-2.0 model, no PyTorch) is the default when the `neural` extra is
  installed. A cross-encoder reranker only helped at 1,000 tokens, so it is opt-in.
- A background worker keeps models loaded for Claude Code hooks (about 0.5 s per hook in
  testing, against 1.9 s to load bge-base in each hook process).

Held-out results (one run): TangleBench evidence recall 1.000 at 1,000 tokens (v0.2: 0.863);
LoCoMo 0.679 / 0.756 / 0.839 / 0.901 at 1k / 2k / 4k / 8k tokens with the neural model,
against 0.496 / 0.603 / 0.743 / 0.879 for plain vector search with the same model. The
0.95 target was reached on LoCoMo dev at 8k (0.952) but not on held-out data.

## Open questions

- Should `hybrid` become the default once routing uses only the hashing part of the vector?
- Should twin projects with unnamed owners ask the user instead of guessing?
- How should notes decay or merge over months of use?
- Answer accuracy with real models on TangleBench (needs an LLM run; not done yet).
