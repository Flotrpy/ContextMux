I built ContextMux, an open-source tool that keeps long AI chats from mixing up topics.

It files every message into a topic thread with a short card (owner, goal, decisions, open questions), and gives the model the right thread plus the best matching messages from the rest of the project, inside a token budget. It runs as a Claude Code plugin, as an MCP server, or as a proxy in front of any OpenAI-compatible model. Everything stays in one local SQLite file, with no API keys and no paid services.

I measured it without calling any model: for each question, did the message that answers it reach the context? On held-out conversations of LoCoMo, a public long-chat benchmark (1,301 questions), it found the answer for 0.839 of questions at a 4,000-token budget, against 0.743 for plain vector search with the same local search model. The first version scored 0.105.

My goal was 0.95. It reached 0.952 on the dev conversations at 8,000 tokens but 0.901 on held-out data, so I'm reporting the held-out number. These are single runs without error bars, and the metric checks that the answer was available, not that a model used it.

Code, data and every result: https://github.com/Flotrpy/ContextMux

#opensource #ai #llm #claudecode
