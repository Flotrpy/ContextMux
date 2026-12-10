Title: Show HN: ContextMux, topic threads and local memory for long AI chats
URL: https://github.com/Flotrpy/ContextMux

ContextMux files each message of a long chat into a topic thread with a small card (owner, goal, decisions), and builds the context for the next prompt from the right thread plus the best matching turns from the rest of the project, within a token budget. It runs as a Claude Code plugin (hooks + MCP), as an MCP server for other clients, or as an OpenAI-compatible proxy. Storage is one SQLite file; search uses SQLite FTS5 plus bge-base-en-v1.5 through ONNX Runtime (no PyTorch, no API keys), or a built-in hashing embedder if you skip that extra.

How I measured it: no model is called. For each question I check whether the labelled answer turn reached the context. On LoCoMo held-out conversations 2-9 (1,301 questions), at 4k tokens it finds 0.839 against 0.743 for plain vector search with the same model; at 8k, 0.901 vs 0.879. The two things that helped most were switching search to a small local model and letting the turns around a hit share its score.

Caveats: I tuned on LoCoMo conversations 0-1, where it reached 0.952 at 8k, and held-out is lower (0.901). Single runs, no error bars, and evidence recall is not answer accuracy. The synthetic benchmark in the repo (TangleBench) is now at 1.000, which mostly says its template cases are solved. Every tuning run is logged in bench/results/TUNING.md.

I'd like feedback on the remaining misses: list questions whose answers are spread over many turns.
