"""Run TangleBench: compare context strategies at equal token budgets.

No model is called. Each condition builds the context it would send for every question, and
the scores check what reached that context against the ground-truth labels:

- evidence recall: share of questions whose answering message(s) made it into the context
- contamination: share of retrieved messages that come from a different topic than the one
  asked about (decision and owner questions)
- tokens sent per question, and milliseconds added per message
- ContextMux only: routing purity / completeness, and whether the question was routed to a
  thread whose card names the right owner

Usage:  uv run python -m bench.tanglebench.run --seeds 0 1 2 3 4 5 6 7 8 9
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from collections import Counter, defaultdict
from pathlib import Path

from contextmux import Keeper, Settings
from contextmux.embed import Embedder, cosine, embed_query, make_embedder, resolve_spec
from contextmux.text import estimate_tokens

from .generate import SPEAKER, generate

OVERHEAD = 4  # tokens per message for role markers


def _fit(msgs: list[dict], budget: int) -> list[dict]:
    out, used = [], 0
    for m in msgs:
        t = estimate_tokens(m["text"]) + OVERHEAD
        if used + t > budget:
            continue
        out.append(m)
        used += t
    return out


def cond_truncate(conv: list[dict], q: dict, budget: int, **_: object) -> dict:
    """What most chat apps do: keep the newest messages that fit."""
    left = budget - estimate_tokens(q["text"]) - OVERHEAD
    kept, used = [], 0
    for m in reversed(conv):
        t = estimate_tokens(m["text"]) + OVERHEAD
        if used + t > left:
            break
        kept.append(m)
        used += t
    return {"mids": [m["mid"] for m in kept], "tokens": used + budget - left}


def cond_vector(
    conv: list[dict], q: dict, budget: int, *, vecs: dict, emb: Embedder, **_: object
) -> dict:
    """Plain vector RAG over every past message, same embedder as ContextMux."""
    qv = embed_query(emb, q["text"])
    ranked = sorted(conv, key=lambda m: -cosine(qv, vecs[m["mid"]]))
    left = budget - estimate_tokens(q["text"]) - OVERHEAD
    kept = _fit(ranked, left)
    used = sum(estimate_tokens(m["text"]) + OVERHEAD for m in kept)
    return {"mids": [m["mid"] for m in kept], "tokens": used + budget - left}


def replay(
    conv: list[dict],
    *,
    notes: bool,
    emb: Embedder,
    retrieval: Embedder | None = None,
    reranker: object | None = None,
) -> tuple[Keeper, float, list[int | None]]:
    s = Settings.from_env(idle_minutes=120.0 if notes else 1e9)
    k = Keeper(
        ":memory:",
        conversation="bench",
        speaker=SPEAKER,
        settings=s,
        embedder=emb,
        retrieval_embedder=retrieval,
        reranker=reranker,
    )
    routed: list[int | None] = []
    t0 = time.perf_counter()
    for m in conv:
        if m["role"] == "user":
            k.ingest(m["text"], created=m["ts"])
            routed.append(k.last_route.thread_id if k.last_route else None)
        else:
            k.ingest(m["text"], role="assistant", created=m["ts"])
            routed.append(None)
    ms = (time.perf_counter() - t0) * 1000 / len(conv)
    if notes:
        # Questions come after a pause: archive whatever is idle by then.
        k.archive_idle(now=conv[-1]["ts"] + 3 * 3600)
    return k, ms, routed


def cond_keeper(conv: list[dict], q: dict, budget: int, *, keeper: Keeper, **_: object) -> dict:
    pkg = keeper.peek(q["text"], budget=budget)
    mids = sorted(pkg.message_ids())
    return {
        "mids": mids,
        "tokens": pkg.tokens(),
        "active_owner": pkg.active.owner,
        "active_thread": pkg.active.id,
    }


def routing_scores(labels: list[dict], routed: list[int | None]) -> dict:
    pairs = [(lab["topic"], r) for lab, r in zip(labels, routed, strict=True) if r is not None]
    by_pred: dict[int, Counter] = defaultdict(Counter)
    by_gold: dict[str, Counter] = defaultdict(Counter)
    for gold, pred in pairs:
        by_pred[pred][gold] += 1
        by_gold[gold][pred] += 1
    n = len(pairs)
    purity = sum(c.most_common(1)[0][1] for c in by_pred.values()) / n
    completeness = sum(c.most_common(1)[0][1] for c in by_gold.values()) / n
    f = 2 * purity * completeness / (purity + completeness)
    return {
        "purity": purity,
        "completeness": completeness,
        "f1": f,
        "threads_predicted": len(by_pred),
        "topics_true": len(by_gold),
    }


def run(
    seeds: list[int],
    budgets: list[int],
    out: Path,
    min_msgs: int,
    embedder: str = "hash",
    retrieval: str | None = None,
    reranker: str | None = None,
) -> dict:
    raw_dir = out / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    emb = make_embedder(embedder)
    st = Settings.from_env(retrieval_embedder=retrieval, reranker=reranker)
    # The vector baseline uses the same embedder as ContextMux's search.
    rspec = resolve_spec(st.retrieval_embedder)
    remb = make_embedder(rspec) if rspec else emb
    rer = None
    if st.reranker:
        from contextmux.rerank import Reranker

        rer = Reranker(st.reranker)
    rx = remb if remb is not emb else None
    agg: dict[str, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    routing: list[dict] = []
    ms_per_msg: dict[str, list[float]] = defaultdict(list)
    conv_tokens: list[int] = []

    for seed in seeds:
        data = generate(seed, min_msgs)
        conv, labels, qs = data["conversation"], data["labels"], data["questions"]
        topic_of = {lab["mid"]: lab["topic"] for lab in labels}
        conv_tokens.append(sum(estimate_tokens(m["text"]) + OVERHEAD for m in conv))
        vecs = {
            m["mid"]: v for m, v in zip(conv, remb.embed([m["text"] for m in conv]), strict=True)
        }
        k_threads, ms_t, routed = replay(conv, notes=False, emb=emb, retrieval=rx, reranker=rer)
        k_notes, ms_n, _ = replay(conv, notes=True, emb=emb, retrieval=rx, reranker=rer)
        ms_per_msg["contextmux_threads"].append(ms_t)
        ms_per_msg["contextmux_notes"].append(ms_n)
        routing.append({"seed": seed, **routing_scores(labels, routed)})

        # Map each ContextMux thread to its majority true topic, to check question routing.
        thread_topic: dict[int, str] = {}
        votes: dict[int, Counter] = defaultdict(Counter)
        for lab, r in zip(labels, routed, strict=True):
            if r is not None:
                votes[r][lab["topic"]] += 1
        thread_topic = {t: c.most_common(1)[0][0] for t, c in votes.items()}

        conditions = {
            "truncate": (cond_truncate, {}),
            "vector_rag": (cond_vector, {"vecs": vecs, "emb": remb}),
            "contextmux_threads": (cond_keeper, {"keeper": k_threads}),
            "contextmux_notes": (cond_keeper, {"keeper": k_notes}),
        }
        rows = []
        for name, (fn, kw) in conditions.items():
            for budget in budgets:
                for q in qs:
                    res = fn(conv, q, budget, **kw)
                    got = set(res["mids"])
                    hit = all(g in got for g in q["gold_mids"])
                    pool = [m for m in res["mids"] if m != conv[0]["mid"]]
                    contam = None
                    if q["type"] != "first_request" and pool:
                        contam = sum(topic_of.get(m) != q["topic"] for m in pool) / len(pool)
                    row = {
                        "seed": seed,
                        "condition": name,
                        "budget": budget,
                        "qid": q["qid"],
                        "type": q["type"],
                        "hit": hit,
                        "tokens": res["tokens"],
                        "contamination": contam,
                        "n_context_msgs": len(res["mids"]),
                    }
                    if "active_owner" in res:
                        row["owner_ok"] = res["active_owner"] == q["owner"]
                        row["thread_ok"] = thread_topic.get(res["active_thread"]) == q["topic"]
                    rows.append(row)
                    agg[name][budget].append(row)
        (raw_dir / f"seed-{seed:03d}.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n"
        )
        k_threads.close()
        k_notes.close()

    def mean(xs: list[float]) -> float | None:
        return sum(xs) / len(xs) if xs else None

    summary: dict = {
        "seeds": seeds,
        "embedder": emb.name,
        "retrieval_embedder": remb.name,
        "reranker": st.reranker or None,
        "budgets": budgets,
        "min_messages": min_msgs,
        "conversation_tokens_mean": mean([float(x) for x in conv_tokens]),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "routing": {
            k: mean([r[k] for r in routing])
            for k in ("purity", "completeness", "f1", "threads_predicted", "topics_true")
        },
        "routing_per_seed": routing,
        "ms_per_message": {k: mean(v) for k, v in ms_per_msg.items()},
        "conditions": {},
    }
    for name, per_budget in agg.items():
        summary["conditions"][name] = {}
        for budget, rows in per_budget.items():
            entry = {
                "questions": len(rows),
                "evidence_recall": mean([float(r["hit"]) for r in rows]),
                "evidence_recall_by_type": {
                    t: mean([float(r["hit"]) for r in rows if r["type"] == t])
                    for t in ("first_request", "decision", "owner")
                },
                "contamination": mean(
                    [r["contamination"] for r in rows if r["contamination"] is not None]
                ),
                "tokens_mean": mean([float(r["tokens"]) for r in rows]),
                "tokens_max": max(r["tokens"] for r in rows),
            }
            if "owner_ok" in rows[0]:
                scored = [r for r in rows if r["type"] != "first_request"]
                entry["owner_on_card"] = mean([float(r["owner_ok"]) for r in scored])
                entry["routed_to_right_thread"] = mean([float(r["thread_ok"]) for r in scored])
            summary["conditions"][name][str(budget)] = entry
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(10)))
    ap.add_argument("--budgets", type=int, nargs="+", default=[1000, 2000])
    ap.add_argument("--min-messages", type=int, default=240)
    ap.add_argument("--out", type=Path, default=Path("bench/results"))
    ap.add_argument("--embedder", default="hash", help="hash, m2v, hybrid, hybrid@0.5, ...")
    ap.add_argument("--retrieval", help="search embedder (also used by the vector baseline)")
    ap.add_argument("--reranker", help="cross-encoder reranker model")
    args = ap.parse_args()
    s = run(
        args.seeds,
        args.budgets,
        args.out,
        args.min_messages,
        args.embedder,
        args.retrieval,
        args.reranker,
    )
    print(
        json.dumps(
            {k: s[k] for k in ("routing", "ms_per_message", "conversation_tokens_mean")}, indent=2
        )
    )
    for name, per in s["conditions"].items():
        for b, e in per.items():
            print(
                f"{name:20s} budget {b:>5}: recall {e['evidence_recall']:.3f} "
                f"contam {e['contamination'] or 0:.3f} tokens {e['tokens_mean']:.0f}"
            )


if __name__ == "__main__":
    main()
