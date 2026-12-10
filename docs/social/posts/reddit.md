Subreddit: r/ClaudeAI (check the subreddit's self-promotion rules first)
Title: I made a free Claude Code plugin that keeps long sessions from mixing up topics (and survives /compact)

I kept losing track in long Claude Code sessions: one project's decisions leaking into another, and early instructions gone after /compact. So I built ContextMux, a plugin that files every prompt into a topic thread and adds a small amount of context to each prompt through hooks.

What Claude gets with a prompt: which thread it was filed under, a short map of the other threads (with owner and latest decision), the active thread's card, and matching notes from earlier sessions. Before /compact it tells the summary to keep threads, owners, decisions and pins; after /compact it re-injects them. There are slash commands (/contextmux:threads, /contextmux:recall, /contextmux:pin, ...) and an MCP server with tools like recall and update_thread.

Practical details:
- Free, Apache-2.0, no API keys. Memory is one SQLite file under ~/.contextmux.
- Needs uv. The first session downloads a 210 MB local search model (ONNX, no PyTorch) in the background; a small background worker keeps it loaded, and hooks took about 0.5 s each in my testing.
- Install: /plugin marketplace add Flotrpy/ContextMux, then /plugin install contextmux@contextmux.

Numbers (no model called, just whether the answer turn reached the context): on held-out LoCoMo conversations, 0.839 at 4k tokens vs 0.743 for plain vector search with the same model. One run each, and it's evidence recall, not answer accuracy.

Repo with the write-up and every result: https://github.com/Flotrpy/ContextMux

Feedback on how it behaves in real sessions would help a lot.
