image: 01-hero.png
I built ContextMux: it sorts long AI chats into topic threads with owners and decisions, and keeps memory in one local SQLite file. Free, no API keys. Works as a Claude Code plugin, an MCP server or a proxy for any OpenAI-compatible model.
---
image: 06-pipeline.png
How it works: route each message to a thread, keep a card per thread, then search the whole project (keywords + a local ONNX model) and pack the best turns into a token budget. The turns next to a hit share its score, because answers usually follow questions.
---
image: 07-context.png
Example: my todo app, then my friend Zayd's todo app, then a trip. Claude Code gets the trip as a new thread plus a map: T2 is Zayd's app, T1 is mine with "Let's use SQLite". It stops mixing up whose project is whose.
---
image: 02-locomo-budgets.png
Held-out LoCoMo, 1,301 questions, share whose answer reached the context at 4k tokens: 0.839 for ContextMux vs 0.743 for plain vector search with the same model. At 8k: 0.901 vs 0.879. v0.1 scored 0.105.
---
image:
Caveats: I aimed for 0.95 and got 0.952 on dev data but 0.901 held out. Evidence recall, not answer accuracy; one run, no error bars; list questions still miss. Code, data and every result: github.com/Flotrpy/ContextMux
