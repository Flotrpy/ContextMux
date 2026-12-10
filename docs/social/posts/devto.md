---
title: I aimed for 95% on LoCoMo with a free, local memory tool. Held-out data said 0.90
published: false
tags: ai, claude, opensource, python
cover_image: {{IMG}}/01-hero.png
---

## The idea

Long AI chats go wrong in a familiar way. I ask about my todo app, then about a friend's todo app, then about a trip, and twenty messages later the model answers about my app with my friend's database. Or the conversation gets compacted and my first instruction is gone.

ContextMux is my attempt to fix that without paying for anything. It files every message into a topic thread, keeps a short card per thread (owner, goal, decisions, open questions), and gives the model the right thread plus the best matching messages from everywhere else, inside a token budget. It runs as a Claude Code plugin, as an MCP server, or as a proxy in front of any OpenAI-compatible model.

The constraints: $0, no API keys, one local SQLite file, and no language model needed to measure it.

Code, data and every result: [github.com/Flotrpy/ContextMux](https://github.com/Flotrpy/ContextMux)

## How it works

![Five steps from a message to a context: route, card, search, score, pack]({{IMG}}/06-pipeline.png)

Each message is routed to a thread with a cheap hashing embedder, keyword overlap and a few rules. For example, a newly named person ("my friend Zayd is building...") gets their own thread, and "my app" never lands in Zayd's. When a prompt comes in, ContextMux searches the whole project with SQLite keywords and vectors over "contextual keys": each message indexed together with its thread title, owner and speaker. Then it packs pins, the thread map, the active card, the newest turns and the best hits until the budget is full.

In Claude Code this arrives as hook context with every prompt:

![Real hook output: the prompt filed under a new thread, a map of the other threads with owners and decisions, and the active card]({{IMG}}/07-context.png)

To measure it without a model I count **evidence recall**: for each question, did the message that answers it reach the context? I use two benchmarks. TangleBench is a synthetic one in the repo, with tangled topics, twin projects owned by different people and an important first message. LoCoMo is a public dataset of ten very long chats (about 14,000 to 27,000 tokens each, estimated) with labelled answer turns. I tuned only on LoCoMo conversations 0-1 and TangleBench seeds 100-119, and report conversations 2-9 (1,301 questions) and seeds 0-9 as held out.

## First results

The first version was good at its own job and bad at memory:

| Held-out | ContextMux v0.1 | Plain vector search |
|---|---:|---:|
| TangleBench, answer in context (1k tokens) | 0.787 | 0.875 |
| TangleBench, off-topic share of context | 0.266 | 0.548 |
| LoCoMo, answer in context (4k tokens) | 0.105 | 0.596 |

It kept the model on topic, but it only searched the active thread. LoCoMo questions are mostly about something said in another session, so it missed almost everything.

## What changed the numbers

I tried to reach 0.95. These are the changes I kept, measured one after another on the dev conversations:

![Dev recall at 4k tokens after each kept change, from 0.683 to 0.904]({{IMG}}/04-dev-steps.png)

| Change | LoCoMo dev, 4k tokens |
|---|---:|
| Starting point (v0.2: contextual keys, a cross-thread section) | 0.683 |
| One ranked list over the project instead of fixed sections | 0.717 |
| Grouped thread headers and date lines, so more turns fit | 0.730 |
| Local neural search model (bge-small via ONNX, no PyTorch) | 0.804 |
| Messages by the one person a question names rank higher | 0.817 |
| The turns before and after a hit share part of its score | 0.883 |
| bge-base instead of bge-small | 0.900 |
| Larger candidate caps | 0.904 |

The neighbor trick is the one I'd keep if I could keep only one ranking change. In a conversation the answer is often the reply to the turn that matches the question, not the matching turn itself.

On held-out data, with the same search model for both:

![Recall by budget on held-out LoCoMo: ContextMux above plain vector search at every budget]({{IMG}}/02-locomo-budgets.png)

| Strategy | 1k | 2k | 4k | 8k |
|---|---:|---:|---:|---:|
| Full history, cut at budget | 0.029 | 0.067 | 0.135 | 0.286 |
| Plain vector search (bge-base) | 0.496 | 0.603 | 0.743 | 0.879 |
| ContextMux, hashing only | 0.582 | 0.683 | 0.759 | 0.818 |
| ContextMux, bge-base | 0.679 | 0.756 | 0.839 | 0.901 |

TangleBench went to 1.000 at 1,000 tokens, both with and without the neural model. Its conversations are template-written, so that mostly says the synthetic cases are solved.

So, no 0.95. On the dev conversations it reached 0.952 at 8k tokens; on held-out data, 0.901. Most remaining misses are list questions like "What activities has Melanie done with her family?", whose answers are spread over more turns than fit the budget.

![By question type at 4k tokens: multi-hop is the weakest at 0.536]({{IMG}}/05-by-type.png)

## Where my benchmark lied to me

1. **A summary counted as the message.** Archived threads become notes, and a summary note claimed the thread's first message as its source. The scorer then counted that message as "in context" although only its title was. I removed the credit; the effect on dev scores was small, but it was wrong.
2. **Results overwriting each other.** In the LoCoMo runner, a loop variable called `name` shadowed the function argument `name`, so every run saved its results as `summary-contextmux.json`, whatever name I gave it. Later runs silently replaced earlier ones.
3. **An unfair baseline.** When ContextMux first used bge-small, the vector baseline still used the hashing embedder. That made ContextMux look better than it was: the baseline jumped from 0.404 to 0.543 at 1k tokens on dev once it used the same model. Now both always share the search model and its query instruction.
4. **An unused budget.** At 8k tokens ContextMux sent only 6,153 tokens on average, because a cap of 100 cross-thread messages stopped it. Raising the caps moved dev recall at 8k from 0.922 to 0.952.
5. **Dev scores that didn't hold.** In v0.2, TangleBench dev recall was 0.976 on 5 seeds and held-out recall was 0.863. I had tuned to five conversations. I grew the dev set to 20 seeds, and I still see a gap on LoCoMo (0.952 dev, 0.901 held-out at 8k).

## What I'd tell myself at the start

- Measure against a public dataset early. My own synthetic benchmark hid the biggest weakness for a whole version.
- Give the baseline the same model you use. Otherwise you measure the model, not your idea.
- Check that the budget is actually used before tuning anything else.
- Keep a held-out split and read it last. My dev numbers were always higher.
- Log every tuning run in the repo; the log caught one of my own wrong claims.

## Honest limits

- Evidence recall checks that the answer reached the context, not that a model answered correctly. No model was called.
- One run per setting, no error bars. The LoCoMo dev set is 230 questions, so dev differences under about 0.02 are noise.
- TangleBench is synthetic and template-written.
- 8,000 tokens is 29-41% of a held-out LoCoMo conversation; the smaller budgets are the harder test.
- The Claude Code hook latency (about 0.5 s with the background worker) was measured on one Linux container.
- Nobody else has reproduced these numbers yet.
- Versions: Python 3.13.18, fastembed 0.9.1, onnxruntime 1.32.0, bge-base-en-v1.5 (ONNX build used by fastembed), MCP Python SDK 2.3.0, Claude Code 2.1.341.

## Try it

In Claude Code:

```text
/plugin marketplace add Flotrpy/ContextMux
/plugin install contextmux@contextmux
```

Reproduce the benchmarks:

```bash
git clone https://github.com/Flotrpy/ContextMux && cd ContextMux
uv sync --extra neural
uv run python -m bench.tanglebench.run --seeds 0 1 2 3 4 5 6 7 8 9
uv run python -m bench.locomo.run --samples 2 3 4 5 6 7 8 9 --budgets 1000 2000 4000 8000
uv run python -m bench.locomo.report
```

Feedback is welcome, especially ideas for the list questions that still miss.
