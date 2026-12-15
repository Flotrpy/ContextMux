<div align="center">

# ContextMux

**Keep long AI chats from mixing up topics, and remember what was decided.**

[![CI](https://github.com/Flotrpy/ContextMux/actions/workflows/ci.yml/badge.svg)](https://github.com/Flotrpy/ContextMux/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757.svg?logo=claude&logoColor=white)](#quick-start-claude-code)
[![MCP server](https://img.shields.io/badge/MCP-server-5A5A5A.svg)](#any-mcp-client-claude-desktop-cursor-zed-)
[![OpenAI-compatible proxy](https://img.shields.io/badge/OpenAI--compatible-proxy-412991.svg)](#any-openai-compatible-chat-app-open-webui-lm-studio-)
[![Local-first](https://img.shields.io/badge/storage-local%20SQLite-003B57.svg?logo=sqlite&logoColor=white)](#your-data)
[![No API keys](https://img.shields.io/badge/API%20keys-none-success.svg)](#your-data)

[Quick start](#quick-start-claude-code) ·
[Other clients](#other-ways-to-use-it) ·
[How it works](#how-it-works) ·
[Benchmarks](#benchmarks) ·
[Configuration](#configuration) ·
[Docs](docs/)

</div>

---

ContextMux sits between you and a chat model. It files every message into a **topic
thread**, gives each thread a short **card** (owner, goal, decisions, open questions), and
hands the model the right thread, a one-line map of the others, and related messages from
other threads and earlier sessions, instead of one long pile. Finished threads become
**local notes** that come back when the topic does.

| | |
|---|---|
| **Model-agnostic** | Claude Code (first-class plugin), Claude Desktop and any MCP client, any OpenAI-compatible chat app, or your own Python code |
| **Local-first** | One SQLite file on your machine. No API keys, no paid services, no account |
| **Survives compaction** | Pinned items, the thread map and decisions are re-injected after `/compact` |
| **Keeps owners apart** | "My app" and "Zayd's app" live in separate threads, and searches respect owners |
| **Fast** | About 0.5 s per Claude Code hook; a background worker keeps the local search model loaded |
| **Measured** | Two benchmarks in the repo, including the public LoCoMo dataset; every number below is reproducible |

### Example

```
You: Help me plan my todo app. Let's use SQLite.
You: My friend Zayd is building a todo app too; Zayd's app uses Postgres.
You: Separately, plan a trip to Montreal in March.
```

What Claude Code receives with the third prompt (real output of the hook):

```
[ContextMux] This prompt was filed under T3 ('Plan a trip to Montreal in March.'), a new thread.

Thread map (no thread is similar enough):
ACTIVE  T3 'Plan a trip to Montreal in March.' | owner user | open
other   T2 "My friend Zayd is building a todo app too; Zayd's app uses…" | owner Zayd | open
other   T1 'Help me plan my todo app.' | owner user | open | latest decision: Let's use SQLite.

Active card:
T3: Plan a trip to Montreal in March.
  owner: user
  status: open
  goal: Plan a trip to Montreal in March.
  mentions: Montreal
```

## The problem

A long chat puts every message on one pile. The model grabs the wrong paper: it answers
about your project with facts from your friend's, or it loses your first message when the
pile gets too tall and the start is cut off (context truncation, or compaction in Claude
Code). ContextMux sorts the pile into labelled folders and keeps the important sheets
pinned.

## Quick start: Claude Code

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) (free). Then, inside
Claude Code:

```
/plugin marketplace add Flotrpy/ContextMux
/plugin install contextmux@contextmux
```

On Claude Code 2.1.275 or later this also works in one step:

```
/plugin install contextmux --marketplace Flotrpy/ContextMux
```

Restart Claude Code. The first session builds the plugin's environment and downloads the
local search model (about 210 MB, once) in the background; until it is ready, search uses
the built-in hashing embedder. From then on, in every project:

| When | What ContextMux does |
|---|---|
| You send a prompt | Files it into a topic thread. If there is more than one topic, adds the thread map and any recalled notes to Claude's context (a few hundred tokens). |
| Claude replies | Stores the reply in the same thread. |
| Before `/compact` | Tells the summary to keep every thread, owner, decision and pin word for word. |
| After `/compact` or resume | Re-injects the thread map, the active card and pinned items. |
| Session ends | Archives the session's threads into notes for this project. |
| Next session | Shows recent threads from earlier sessions; recalls matching notes per prompt. |

Claude also gets an MCP server with tools (`recall`, `update_thread`, `remember`, `pin`,
`close_thread`, `list_threads`, ...) and these slash commands:

| Command | Does |
|---|---|
| `/contextmux:threads [all]` | show the thread map |
| `/contextmux:thread <id> [title: ...] [owner: ...]` | show a card, or fix it |
| `/contextmux:recall <query> [owner:<name>]` | search notes from earlier threads and sessions |
| `/contextmux:remember <text>` | save a lasting decision or fact |
| `/contextmux:pin <text \| M-0042 \| --project text>` | never drop this, even after `/compact` |
| `/contextmux:close-thread [id]` | finish a topic and archive it |

Set your name so threads show you as the owner instead of `user`:

```bash
export CONTEXTMUX_SPEAKER="Sam"
```

**Without the plugin system** (for example after `pip install`), this writes the same hooks
into `~/.claude/settings.json` and registers the MCP server:

```bash
contextmux claude install            # --scope project for one repo only
```

`contextmux claude uninstall` removes exactly what it added.

## Other ways to use it

### Install

ContextMux is not on PyPI yet. Install from GitHub:

```bash
pip install "contextmux[neural] @ git+https://github.com/Flotrpy/ContextMux"
```

The `neural` extra adds local neural search (fastembed / ONNX Runtime, no PyTorch; the
210 MB model downloads once on first use). Leave it out (`pip install
"git+https://github.com/Flotrpy/ContextMux"`) for a smaller install with no download; search
then uses the built-in hashing embedder, which scores lower on LoCoMo (see Benchmarks).

or run it without installing:

```bash
uvx --from "git+https://github.com/Flotrpy/ContextMux" contextmux --help
```

### Any MCP client (Claude Desktop, Cursor, Zed, ...)

Add this to the client's MCP config (for Claude Desktop: `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "contextmux": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Flotrpy/ContextMux", "contextmux", "mcp"]
    }
  }
}
```

Clients without hooks call `route_message` before answering and `record_reply` after; the
server's instructions tell the model how. See [examples/](examples/).

### Any OpenAI-compatible chat app (Open WebUI, LM Studio, scripts, ...)

```bash
pip install "contextmux[server] @ git+https://github.com/Flotrpy/ContextMux"
contextmux serve --upstream http://localhost:11434/v1     # Ollama, llama.cpp, vLLM, ...
```

Point the app's base URL at `http://127.0.0.1:8787/v1`. ContextMux sorts each chat and
forwards a budgeted, sorted context to the real model. Send the header
`X-ContextMux-Conversation: <id>` to keep separate chats apart. Streaming works.
`GET /threads` and `GET /threads/{id}` show what it did.

### Terminal chat with a local model

```bash
ollama pull qwen2.5:3b
contextmux chat                      # /threads, /recall, /pin, /close inside the chat
```

### Python

```python
from contextmux import Keeper

keeper = Keeper("memory.db", speaker="Sam")
ctx = keeper.add_user_message("Help me plan my todo app. Let's use SQLite.")
messages = ctx.to_openai_messages(system_prompt="You are helpful.")  # send to any model
keeper.add_assistant_message(reply)

keeper.threads()  # thread cards
keeper.recall("todo app database")  # long-term notes
keeper.pin("Always answer in under 150 words")
keeper.close_thread()  # archive the active thread into notes
```

## How it works

```mermaid
flowchart LR
  M[New message] --> R[Router<br/>picks a thread]
  R --> C[Thread cards<br/>owner, goal, decisions]
  C --> B[Context builder<br/>map + right thread + pins]
  B --> L[Any chat model]
  C -- thread done or idle --> A[Archiver]
  A --> N[(Notes + entity graph<br/>SQLite)]
  N --> T[Retriever<br/>keywords + vectors + graph]
  T --> B
```

1. **Router.** Each message is embedded and compared with every open thread (its centroid,
   its recent messages, its card's entities and owner). A clear match joins that thread; a
   weak match starts a new one. A newly named person ("my friend Zayd is building...")
   starts their own thread; "my app" never goes to someone else's. Short follow-ups ("yes,
   do that") stay in the current thread; "separately" or "on another note" leans new. An
   optional small local model breaks close ties.
2. **Thread cards.** Title, owner, goal, status, decisions, open questions and entities,
   updated on every message by cheap rules, or by a helper model, or by Claude itself
   through `update_thread`.
3. **Context builder.** Within a token budget: pinned items (never dropped, including your
   first message), the thread map, the active card, the newest messages of the active
   thread, then the best search hits from the whole project, each grouped under its thread,
   owner and date so the model can tell them apart.
4. **Archiver.** Done or idle threads become notes: a summary, each decision, open
   questions, linked by the people, projects and tools they mention.
5. **Search.** One ranked list over the project: SQLite FTS5 keywords and vector similarity
   over "contextual keys" (each message indexed with its thread title, owner and speaker),
   merged with reciprocal rank fusion. Turns next to a hit share part of its score (an answer
   usually follows the question), messages by the one person a question names rank higher,
   and "what did we decide" questions also rank decision messages. A named owner filters out
   other owners' threads, so one person's project never answers for another's.

Routing uses a built-in hashing embedder: instant, deterministic, no download. Search uses
`bge-base-en-v1.5` (local, ONNX, through [fastembed](https://github.com/qdrant/fastembed))
when the `neural` extra is installed, and the hashing embedder otherwise. In Claude Code a
background worker (`contextmux worker`, listening on 127.0.0.1 only, stops after 30 idle
minutes) keeps the model loaded, so hooks stay fast. Other choices:

```bash
export CONTEXTMUX_RETRIEVAL_EMBEDDER=fe:BAAI/bge-small-en-v1.5   # smaller, 67 MB
export CONTEXTMUX_RETRIEVAL_EMBEDDER=m2v     # 30 MB static model, needs the `fast` extra
export CONTEXTMUX_RETRIEVAL_EMBEDDER=        # hashing only, no download
export CONTEXTMUX_RERANKER=Xenova/ms-marco-MiniLM-L-6-v2       # optional cross-encoder
```

Switching embedders re-embeds the stored memory once, automatically.

## Benchmarks

No language model is called in either benchmark. Each strategy builds the context it would
send, and the score checks whether the message that answers the question reached it.
Settings were tuned on separate dev data ([TUNING.md](bench/results/TUNING.md)); the tables
below are held out. One run each, no error bars. "Neural" means the default search model
with the `neural` extra (bge-base-en-v1.5); "hash" means no extra. The plain vector
baseline always uses the same embedder as ContextMux's search.

### TangleBench (synthetic, in this repo)

[TangleBench](bench/) generates tangled chats: 10 conversations (seeds 0-9), 3 to 8 topics
woven over 240 messages (about 4,560 tokens), two similar projects owned by different
people, a topic that returns after a three-hour gap, and an important first message.
Full tables: [neural](bench/results/RESULTS.md), [hash](bench/results/hash-only/RESULTS.md).

| Strategy (1,000-token budget) | Answer in context | First message in context | Owner questions | Off-topic share | Tokens sent |
|---|---:|---:|---:|---:|---:|
| Full history, cut at budget | 0.225 | 0.000 | 0.350 | 0.793 | 991 |
| Plain vector search (neural) | 0.875 | 0.000 | 1.000 | 0.548 | 997 |
| ContextMux v0.1 | 0.787 | 1.000 | 0.650 | 0.266 | 726 |
| ContextMux v0.2 | 0.863 | 1.000 | 0.950 | 0.314 | 757 |
| **ContextMux v0.3, hash** | **1.000** | **1.000** | **1.000** | 0.258 | 818 |
| **ContextMux v0.3, neural** | **1.000** | **1.000** | **1.000** | 0.260 | 906 |

v0.3 also reaches 1.000 at 2,000 tokens. Routing F1 is 0.885. TangleBench is template-written,
so a perfect score here mostly shows that the synthetic cases are solved; LoCoMo below is
the harder test.

### LoCoMo (public, real-style long chats)

[LoCoMo](https://github.com/snap-research/locomo) (Maharana et al., ACL 2024) has 10 very
long multi-session conversations (about 14,000 to 27,000 tokens each) with labelled answer
turns. Held-out conversations 2-9, 1,301 questions (categories 1-4). Full table, per
question type: [bench/results/locomo/RESULTS.md](bench/results/locomo/RESULTS.md).

| Strategy | 1,000 tokens | 2,000 tokens | 4,000 tokens | 8,000 tokens |
|---|---:|---:|---:|---:|
| Full history, cut at budget | 0.029 | 0.067 | 0.135 | 0.286 |
| Plain vector search, hash | 0.429 | 0.509 | 0.596 | 0.695 |
| Plain vector search, neural | 0.496 | 0.603 | 0.743 | 0.879 |
| ContextMux v0.1 (hash) | 0.085 | 0.100 | 0.105 | - |
| ContextMux v0.2 (hash) | 0.371 | 0.600 | 0.651 | - |
| ContextMux v0.3, hash | 0.582 | 0.683 | 0.759 | 0.818 |
| **ContextMux v0.3, neural** | **0.679** | **0.756** | **0.839** | **0.901** |

With the same search model, v0.3 finds more answers than plain vector search at every
budget (0.839 vs 0.743 at 4,000 tokens). It does not reach 0.95 on held-out data: on the
dev conversations it reached 0.952 at 8,000 tokens, on held-out 0.901. Most remaining
misses are list questions ("What activities has Melanie done with her family?") whose
answers are spread over many turns that do not all fit the budget. 8,000 tokens is 29-41%
of a held-out conversation, so the smaller budgets are the harder test.

Reproduce (TangleBench took 11 seconds with hash in the 4-core Linux container used here;
LoCoMo downloads the data on first run and takes several minutes with the neural model):

```bash
uv sync --extra neural
uv run python -m bench.tanglebench.run --seeds 0 1 2 3 4 5 6 7 8 9
uv run python -m bench.tanglebench.report
uv run python -m bench.locomo.run --samples 2 3 4 5 6 7 8 9 --budgets 1000 2000 4000 8000 --name v0.3-bge-base-heldout-samples-2-9
CONTEXTMUX_RETRIEVAL_EMBEDDER= uv run python -m bench.locomo.run --samples 2 3 4 5 6 7 8 9 --budgets 1000 2000 4000 8000 --name v0.3-hash-heldout-samples-2-9
uv run python -m bench.locomo.report
```

## Configuration

All settings are environment variables; none are required.

| Variable | Default | Meaning |
|---|---|---|
| `CONTEXTMUX_HOME` | `~/.contextmux` | where the database, hook log and session state live |
| `CONTEXTMUX_DB` | `$CONTEXTMUX_HOME/memory.db` | the SQLite file |
| `CONTEXTMUX_SPEAKER` | `user` | your name, used as the owner of your threads |
| `CONTEXTMUX_SPACE` | git root of the current folder | memory space (one per project) |
| `CONTEXTMUX_EMBEDDER` | `hash` | routing embedder: `hash`, `hash:1024`, `m2v`, `hybrid`, `fe:<model>` or `st:<model>` |
| `CONTEXTMUX_RETRIEVAL_EMBEDDER` | `auto` | search embedder: `auto` (bge-base with the `neural` extra, else the routing embedder), `fe:<model>`, `m2v`, or empty |
| `CONTEXTMUX_RERANKER` | off | cross-encoder for the top search hits, e.g. `Xenova/ms-marco-MiniLM-L-6-v2` (`neural` extra) |
| `CONTEXTMUX_WORKER` | `auto` | background worker for Claude Code hooks: `auto` (only with a model), `on`, `off` |
| `CONTEXTMUX_BUDGET_TOKENS` | `4000` | context budget for the proxy, chat and library |
| `CONTEXTMUX_HOOK_BUDGET_TOKENS` | `900` | budget for what Claude Code hooks add per prompt |
| `CONTEXTMUX_CROSS_THREAD` | `1` | add related messages from other threads and earlier sessions (`0` turns it off) |
| `CONTEXTMUX_CROSS_K` | `400` | most related messages to add from other threads |
| `CONTEXTMUX_RECENT_SHARE` | `0.2` | share of the remaining budget kept for the newest messages of the active thread |
| `CONTEXTMUX_NEIGHBOR_WEIGHT` | `0.6` | share of a search hit's score given to the turns right before and after it |
| `CONTEXTMUX_SPEAKER_BOOST` | `0.5` | extra weight for messages by the one speaker a question names |
| `CONTEXTMUX_CONTEXTUAL_KEYS` | `1` | index each message with its thread title, owner and speaker |
| `CONTEXTMUX_IDLE_MINUTES` | `120` | quiet time before a thread is paused and archived |
| `CONTEXTMUX_HELPER_BASE_URL` | off | OpenAI-compatible endpoint for the optional helper model (e.g. `http://localhost:11434/v1`) |
| `CONTEXTMUX_HELPER_MODEL` | `qwen2.5:3b` | helper model for card updates and tie-breaks |
| `CONTEXTMUX_UPSTREAM_BASE_URL` | `http://localhost:11434/v1` | model for `chat` and `serve` |
| `CONTEXTMUX_UPSTREAM_MODEL` | `qwen2.5:3b` | |

Router thresholds (`CONTEXTMUX_JOIN_THRESHOLD`, `CONTEXTMUX_NEW_THRESHOLD`, ...) and the
other search settings are listed in [src/contextmux/config.py](src/contextmux/config.py).

## Your data

One SQLite file you can open, back up or delete. Inspect it with `contextmux threads --all`,
`contextmux export`, or any SQLite browser. `contextmux reset --yes` deletes the current
project's memory; `--everything` deletes all of it. Nothing leaves your machine unless you
point the helper or upstream model at a hosted endpoint.

To move notes and pins to another machine or project, run `contextmux export -o memory.json`
there and `contextmux import memory.json` (add `--dry-run` to count first) on the other side. Imports
skip duplicates, so they are safe to repeat. Threads and raw messages are not restored.

## Limits

- Routing uses heuristics plus embeddings, not understanding. It can merge two similar
  topics or split one; fix a card with `update_thread` or `/contextmux:thread`.
- Routing uses the hashing embedder, which matches words, not meaning. Search uses the
  neural model only with the `neural` extra; without it, LoCoMo scores are lower (table
  above).
- Owner detection reads patterns like "Zayd's app" and "my friend Zayd"; other phrasings
  fall back to the speaker.
- Both benchmarks check whether the answer reached the context, not whether a model
  answered correctly. TangleBench is synthetic and template-written. Single runs, no error
  bars.
- Tested with Python 3.13, Claude Code 2.1.340 and MCP Python SDK 2.3.0 on Linux. CI covers
  Python 3.11 to 3.13 on Linux, macOS and Windows.

## Development

```bash
git clone https://github.com/Flotrpy/ContextMux && cd ContextMux
uv sync
uv run pytest
uv run ruff check . && uv run mypy
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [PLAN.md](PLAN.md) for design decisions and
[docs/](docs/) for details on the Claude Code integration and the architecture.

## Credits

The long-term half builds on the idea behind [Mnemo](https://github.com/zaydmulani09/mnemo),
a local knowledge-graph memory server for chatbots. ContextMux adds embeddings and routes the
live conversation into threads. The Membox paper (2026), which groups consecutive same-topic
turns into memory boxes, is the closest research idea; ContextMux lets topics interleave and
return, and tracks owners.

## License

Apache-2.0. See [LICENSE](LICENSE).
