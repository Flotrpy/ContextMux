"""Evidence recall on LoCoMo, a public benchmark of very long multi-session chats.

LoCoMo (Maharana et al., ACL 2024, https://github.com/snap-research/locomo) has 10
conversations of 19 to 35 sessions (about 11k to 22k tokens each) with question-answer pairs
whose answering turns are labelled ("evidence": ["D1:3"]). The data has no license file, so
it is downloaded at run time into bench/data/ and never committed.

No model is called. Each condition builds the context it would send for every question,
and the score is the share of questions whose evidence turns all reached that context.
Categories 1-4 are used (multi-hop, temporal, open-domain, single-hop); category 5
(adversarial) has no answer evidence by design.

Usage:  uv run python -m bench.locomo.run
"""

from __future__ import annotations

import argparse
import json
import platform
import time
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from contextmux import Keeper, Settings
from contextmux.embed import Embedder, make_embedder

from ..tanglebench.run import cond_keeper, cond_truncate, cond_vector

URL = "https://raw.githubusercontent.com/snap-research/locomo/main/data/locomo10.json"
CATEGORIES = {1: "multi-hop", 2: "temporal", 3: "open-domain", 4: "single-hop"}


def load(path: Path) -> list[dict]:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, path)
    return list(json.loads(path.read_text()))


def _ts(stamp: str) -> float:
    return datetime.strptime(stamp.strip(), "%I:%M %p on %d %B, %Y").timestamp()


def flatten(sample: dict) -> tuple[list[dict], list[dict]]:
    """Turn one LoCoMo sample into (conversation, questions) in TangleBench's format."""
    c = sample["conversation"]
    n = 1
    while f"session_{n + 1}" in c:
        n += 1
    conv: list[dict] = []
    dia_to_mid: dict[str, str] = {}
    for i in range(1, n + 1):
        turns = c.get(f"session_{i}") or []
        base = _ts(c[f"session_{i}_date_time"])
        for j, t in enumerate(turns):
            text = t["text"]
            if t.get("blip_caption"):
                text += f" [shares {t['blip_caption']}]"
            mid = f"M-{len(conv) + 1:04d}"
            dia_to_mid[t["dia_id"]] = mid
            conv.append(
                {
                    "mid": mid,
                    "role": "user",
                    "speaker": t["speaker"],
                    "text": text,
                    "ts": base + 30 * j,
                    "session": i,
                }
            )
    qs = []
    for k, q in enumerate(sample["qa"]):
        cat = q.get("category")
        ev = [dia_to_mid[e.strip()] for e in q.get("evidence", []) if e.strip() in dia_to_mid]
        if cat not in CATEGORIES or not ev:
            continue
        qs.append(
            {
                "qid": f"{sample['sample_id']}-{k}",
                "type": CATEGORIES[cat],
                "text": q["question"],
                "gold_mids": ev,
                "topic": None,
                "owner": None,
            }
        )
    return conv, qs


def replay(
    conv: list[dict],
    embedder: Embedder,
    settings: Settings,
    retrieval: Embedder | None = None,
    reranker: object | None = None,
) -> tuple[Keeper, float]:
    k = Keeper(
        ":memory:",
        conversation="locomo",
        speaker="user",
        settings=settings,
        embedder=embedder,
        retrieval_embedder=retrieval,
        reranker=reranker,
    )
    t0 = time.perf_counter()
    for m in conv:
        k.ingest(m["text"], speaker=m["speaker"], created=m["ts"])
    ms = (time.perf_counter() - t0) * 1000 / len(conv)
    k.archive_idle(now=conv[-1]["ts"] + 24 * 3600)
    return k, ms


def run(
    data_path: Path,
    budgets: list[int],
    out: Path,
    embedder_spec: str,
    samples: list[int] | None = None,
    name: str | None = None,
    retrieval_spec: str | None = None,
    reranker_spec: str | None = None,
) -> dict:
    data = load(data_path)
    emb = make_embedder(embedder_spec)
    settings = Settings.from_env(
        embedder=embedder_spec, retrieval_embedder=retrieval_spec, reranker=reranker_spec
    )
    # The vector baseline uses the same embedder as ContextMux's search, so the comparison
    # is fair.
    remb = make_embedder(settings.retrieval_embedder) if settings.retrieval_embedder else emb
    rer = None
    if settings.reranker:
        from contextmux.rerank import Reranker

        rer = Reranker(settings.reranker)
    rows: list[dict] = []
    ms: list[float] = []
    picked = [d for i, d in enumerate(data) if samples is None or i in samples]
    for sample in picked:
        conv, qs = flatten(sample)
        vecs = {
            m["mid"]: v for m, v in zip(conv, remb.embed([m["text"] for m in conv]), strict=True)
        }
        keeper, t = replay(conv, emb, settings, remb if remb is not emb else None, rer)
        ms.append(t)
        conditions = {
            "truncate": (cond_truncate, {}),
            "vector_rag": (cond_vector, {"vecs": vecs, "emb": remb}),
            "contextmux": (cond_keeper, {"keeper": keeper}),
        }
        for cond, (fn, kw) in conditions.items():
            for budget in budgets:
                for q in qs:
                    res = fn(conv, q, budget, **kw)
                    got = set(res["mids"])
                    rows.append(
                        {
                            "sample": sample["sample_id"],
                            "condition": cond,
                            "budget": budget,
                            "qid": q["qid"],
                            "type": q["type"],
                            "hit_all": all(g in got for g in q["gold_mids"]),
                            "hit_any": any(g in got for g in q["gold_mids"]),
                            "tokens": res["tokens"],
                        }
                    )
        keeper.close()

    out.mkdir(parents=True, exist_ok=True)
    tag = name or embedder_spec.replace(":", "_").replace("/", "_").replace("@", "_")
    (out / f"raw-{tag}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def mean(xs: list[float]) -> float | None:
        return sum(xs) / len(xs) if xs else None

    grouped: dict[str, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[r["condition"]][r["budget"]].append(r)
    summary: dict = {
        "embedder": embedder_spec,
        "retrieval_embedder": settings.retrieval_embedder or embedder_spec,
        "reranker": settings.reranker or None,
        "budgets": budgets,
        "samples": [s["sample_id"] for s in picked],
        "sample_indexes": samples if samples is not None else list(range(len(data))),
        "questions_per_condition_budget": len(rows) // max(1, 3 * len(budgets)),
        "ms_per_message": mean(ms),
        "python": platform.python_version(),
        "conditions": {},
    }
    for name, per in grouped.items():
        summary["conditions"][name] = {
            str(b): {
                "recall_all": mean([float(r["hit_all"]) for r in rs]),
                "recall_any": mean([float(r["hit_any"]) for r in rs]),
                "by_type": {
                    t: mean([float(r["hit_all"]) for r in rs if r["type"] == t])
                    for t in CATEGORIES.values()
                },
                "tokens_mean": mean([float(r["tokens"]) for r in rs]),
            }
            for b, rs in sorted(per.items())
        }
    (out / f"summary-{tag}.json").write_text(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, default=Path("bench/data/locomo10.json"))
    ap.add_argument("--budgets", type=int, nargs="+", default=[1000, 2000, 4000])
    ap.add_argument("--embedder", default="hash")
    ap.add_argument("--samples", type=int, nargs="*", help="sample indexes (default: all 10)")
    ap.add_argument("--out", type=Path, default=Path("bench/results/locomo"))
    ap.add_argument("--name", help="file tag for raw-*.jsonl and summary-*.json")
    ap.add_argument("--retrieval", help="search embedder (also used by the vector baseline)")
    ap.add_argument("--reranker", help="cross-encoder reranker model")
    args = ap.parse_args()
    s = run(
        args.data,
        args.budgets,
        args.out,
        args.embedder,
        args.samples,
        args.name,
        args.retrieval,
        args.reranker,
    )
    print(
        f"embedder {s['embedder']}, {s['questions_per_condition_budget']} questions, "
        f"{s['ms_per_message']:.1f} ms/message"
    )
    for name, per in s["conditions"].items():
        for b, e in per.items():
            print(
                f"{name:12s} budget {b:>5}: recall {e['recall_all']:.3f} "
                f"(any {e['recall_any']:.3f}) tokens {e['tokens_mean']:.0f}"
            )


if __name__ == "__main__":
    main()
