# Tuning runs on dev data

Every row is one real run of the commands in `bench/` with the settings shown as
`CONTEXTMUX_*` environment variables. Dev data only: TangleBench seeds 100-104 (240+
messages each) and LoCoMo sample indexes 0-1 (conv-26, conv-30). Held-out results are in
[RESULTS.md](RESULTS.md) and [locomo/RESULTS.md](locomo/RESULTS.md).

Columns: embedder, join and new thresholds, `recent_share`, `map_max_threads`,
`cross_min_score`; TangleBench routing F1 (`-` = not recorded in that sweep), ContextMux
evidence recall and contamination at 1,000 tokens, recall at 2,000 tokens; LoCoMo
ContextMux recall at 1k / 2k / 4k tokens; LoCoMo plain vector search recall with the same
embedder (`-` = not recorded).

| Embedder | Join | New | Recent share | Map | Cross min | Tangle F1 | Tangle recall 1k | Contam 1k | Tangle recall 2k | LoCoMo 1k | LoCoMo 2k | LoCoMo 4k | Vector LoCoMo 1k/2k/4k |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| hash | 0.30 | 0.16 | 0.25 | 5 | 0.08 | - | 0.927 | 0.304 | 0.951 | 0.404 | 0.578 | 0.696 | - |
| hash | 0.30 | 0.16 | 0.25 | 12 | 0.08 | - | 0.927 | 0.298 | 0.951 | 0.317 | 0.570 | 0.696 | - |
| hash | 0.30 | 0.16 | 0.25 | 5 | 0.15 | - | 0.927 | 0.304 | 0.951 | 0.404 | 0.578 | 0.696 | - |
| hash | 0.30 | 0.16 | 0.25 | 12 | 0.15 | - | 0.927 | 0.299 | 0.951 | 0.317 | 0.570 | 0.696 | - |
| hash | 0.30 | 0.16 | 0.5 | 5 | 0.08 | - | 0.951 | 0.265 | 0.976 | 0.317 | 0.539 | 0.704 | - |
| hash | 0.30 | 0.16 | 0.5 | 12 | 0.08 | - | 0.951 | 0.263 | 0.976 | 0.278 | 0.535 | 0.696 | - |
| hash | 0.30 | 0.16 | 0.5 | 5 | 0.15 | - | 0.951 | 0.265 | 0.976 | 0.317 | 0.539 | 0.704 | - |
| hash | 0.30 | 0.16 | 0.5 | 12 | 0.15 | - | 0.951 | 0.263 | 0.976 | 0.278 | 0.535 | 0.696 | - |
| hash | 0.30 | 0.16 | 0.5 | 5 | 0.15 | 0.874 | 0.951 | 0.265 | 0.976 | 0.317 | 0.539 | 0.704 | 0.404 / 0.470 / 0.591 |
| hash | 0.30 | 0.26 | 0.5 | 5 | 0.15 | 0.876 | 0.976 | 0.239 | 1.0 | 0.278 | 0.530 | 0.683 | 0.404 / 0.470 / 0.591 |
| hash | 0.42 | 0.16 | 0.5 | 5 | 0.15 | 0.874 | 0.951 | 0.265 | 0.976 | 0.326 | 0.535 | 0.700 | 0.404 / 0.470 / 0.591 |
| hash | 0.42 | 0.26 | 0.5 | 5 | 0.15 | 0.876 | 0.976 | 0.239 | 1.0 | 0.274 | 0.539 | 0.683 | 0.404 / 0.470 / 0.591 |
| m2v | 0.30 | 0.16 | 0.5 | 5 | 0.15 | 0.842 | 0.902 | 0.272 | 0.951 | 0.413 | 0.583 | 0.661 | 0.474 / 0.613 / 0.739 |
| m2v | 0.30 | 0.26 | 0.5 | 5 | 0.15 | 0.864 | 0.927 | 0.216 | 0.976 | 0.270 | 0.548 | 0.670 | 0.474 / 0.613 / 0.739 |
| m2v | 0.42 | 0.16 | 0.5 | 5 | 0.15 | 0.842 | 0.902 | 0.272 | 0.951 | 0.400 | 0.578 | 0.678 | 0.474 / 0.613 / 0.739 |
| m2v | 0.42 | 0.26 | 0.5 | 5 | 0.15 | 0.864 | 0.927 | 0.216 | 0.976 | 0.270 | 0.548 | 0.670 | 0.474 / 0.613 / 0.739 |
| hybrid@0.5 | 0.30 | 0.16 | 0.5 | 5 | 0.15 | 0.839 | 0.927 | 0.269 | 0.951 | 0.283 | 0.543 | 0.657 | 0.483 / 0.570 / 0.713 |
| hybrid@0.5 | 0.30 | 0.26 | 0.5 | 5 | 0.15 | 0.863 | 0.951 | 0.223 | 0.976 | 0.283 | 0.543 | 0.683 | 0.483 / 0.570 / 0.713 |
| hybrid@0.5 | 0.42 | 0.16 | 0.5 | 5 | 0.15 | 0.839 | 0.927 | 0.269 | 0.951 | 0.287 | 0.548 | 0.657 | 0.483 / 0.570 / 0.713 |
| hybrid@0.5 | 0.42 | 0.26 | 0.5 | 5 | 0.15 | 0.863 | 0.951 | 0.223 | 0.976 | 0.283 | 0.543 | 0.687 | 0.483 / 0.570 / 0.713 |
| hybrid@0.75 | 0.30 | 0.16 | 0.5 | 5 | 0.15 | 0.839 | 0.902 | 0.32 | 0.927 | 0.483 | 0.622 | 0.652 | 0.496 / 0.609 / 0.726 |
| hybrid@0.75 | 0.30 | 0.26 | 0.5 | 5 | 0.15 | 0.859 | 0.927 | 0.273 | 0.951 | 0.361 | 0.596 | 0.674 | 0.496 / 0.609 / 0.726 |
| hybrid@0.75 | 0.42 | 0.16 | 0.5 | 5 | 0.15 | 0.839 | 0.902 | 0.32 | 0.927 | 0.487 | 0.617 | 0.661 | 0.496 / 0.609 / 0.726 |
| hybrid@0.75 | 0.42 | 0.26 | 0.5 | 5 | 0.15 | 0.859 | 0.927 | 0.273 | 0.951 | 0.365 | 0.596 | 0.674 | 0.496 / 0.609 / 0.726 |
| hash | 0.30 | 0.16 | 0.35 | 5 | 0.15 | 0.874 | 0.951 | 0.288 | 0.951 | 0.370 | 0.561 | 0.696 | - |
| hash | 0.30 | 0.26 | 0.35 | 5 | 0.15 | 0.876 | 0.976 | 0.259 | 0.976 | 0.361 | 0.561 | 0.683 | - |
| hash | 0.30 | 0.16 | 0.4 | 5 | 0.15 | 0.874 | 0.951 | 0.281 | 0.951 | 0.365 | 0.543 | 0.696 | - |
| hash | 0.30 | 0.26 | 0.4 | 5 | 0.15 | 0.876 | 0.976 | 0.253 | 0.976 | 0.326 | 0.557 | 0.683 | - |

Chosen defaults: hashing embedder, join 0.30, new 0.26, recent share 0.35, map 5. It had
the best TangleBench recall at 1k (0.976) with lower contamination than the old setting
(0.259 vs 0.265), at the cost of LoCoMo recall at 4k (0.683 vs 0.704). `hybrid@0.75` with
new 0.16 reached the best LoCoMo recall at 1k and 2k (0.483, 0.622) but lowered routing F1
to 0.839 and raised contamination to 0.32, so it stays opt-in. These runs used
`recent_share` 0.5 for the embedder rows; embedders were not re-run at 0.35.

## v0.3 dev runs

Same dev data, but TangleBench dev grew to seeds 100-119 (20 conversations). Each row is one
real run; later rows include the changes above them. TangleBench: ContextMux evidence recall
at 1,000 / 2,000 tokens and contamination at 1,000. LoCoMo: ContextMux evidence recall at
1k / 2k / 4k tokens (8k where noted). `-` = not run.

| Change | Search embedder | Tangle 1k | Tangle 2k | Contam 1k | LoCoMo 1k / 2k / 4k |
|---|---|---:|---:|---:|---|
| v0.2 defaults (starting point) | hash | 0.904 | 0.946 | 0.262 | 0.361 / 0.561 / 0.683 |
| Decision-aware thread search | hash | 0.946 | 0.970 | 0.260 | 0.322 / 0.552 / 0.683 |
| Thread search k=12 | hash | 0.958 | 0.982 | 0.225 | 0.217 / 0.557 / 0.687 |
| One ranked list, thread weight 2.0 | hash | 0.922 | 0.988 | 0.174 | 0.196 / 0.504 / 0.674 |
| Thread weight 0, recent share 0.2 | hash | 0.946 | 0.994 | 0.214 | 0.474 / 0.609 / 0.674 |
| Cross cap 100, pool 300 | hash | 0.946 | 0.994 | 0.214 | 0.474 / 0.617 / 0.717 |
| Compact grouped lines (pool 200) | hash | 0.964 | 1.000 | 0.224 | 0.483 / 0.617 / 0.730 |
| Search embedder m2v (potion-base-8M) | m2v | 0.964 | 1.000 | 0.224 | 0.570 / 0.687 / 0.791 |
| Search embedder bge-small (fastembed) | bge-small | 0.994 | 1.000 | 0.216 | 0.600 / 0.704 / 0.804 |
| + MiniLM-L6 reranker, fuse, k=40 | bge-small | 1.000 | 1.000 | 0.219 | 0.657 / 0.722 / 0.804 |
| Named-speaker boost 0.5 (no reranker) | bge-small | - | - | - | 0.617 / 0.739 / 0.817 |
| Neighbor weight 0.6 | bge-small | 1.000 | 1.000 | 0.206 | 0.678 / 0.783 / 0.883 |
| Neighbor weight 0.6 | hash | 0.982 | 1.000 | 0.212 | 0.548 / 0.722 / 0.796 |
| Short map/card under 1,500 tokens | hash | 0.988 | 1.000 | 0.224 | 0.583 / 0.722 / 0.796 |
| Search embedder bge-base | bge-base | - | - | - | 0.713 / 0.835 / 0.900 |
| bge-base with its query instruction | bge-base | 1.000 | 1.000 | 0.231 | 0.726 / 0.826 / 0.891 |
| + MiniLM-L6 reranker, fuse, k=150 | bge-base | - | - | - | 0.735 / 0.830 / 0.891 |
| + MiniLM-L6 reranker, replace, k=150 | bge-base | - | - | - | 0.748 / 0.783 / 0.865 |
| Cross cap 400, pool 400 (4k / 8k) | bge-base | 1.000 | 1.000 | 0.231 | 4k 0.904, 8k 0.952 |

Other settings tried and not kept: recent share 0.1 / 0.3, neighbor window 2, neighbor
weight 0.4 / 0.8 / 1.0 and speaker boost 1.0 with bge-base (all within about 0.01-0.03 of
the kept values, which is 2 to 7 of 230 dev questions), bge-reranker-base as reranker
(0.730 / 0.791 / 0.883 with bge-small), potion-retrieval-32M and potion-base-32M.

Kept defaults: one ranked list, thread weight 0, recent share 0.2, neighbor weight 0.6,
speaker boost 0.5, cross cap 400, pool 400, short map under 1,500 tokens. Search embedder
`auto`: bge-base-en-v1.5 with the `neural` extra, else hashing. No reranker by default: it
helped at 1,000 tokens only.
