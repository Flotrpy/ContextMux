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
