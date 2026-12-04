# BFCL v3 live sets (final test, scored once), winner R0

Qwen2.5-0.5B-Instruct Q4_K_M through Lemonade 2026.49.0 on AMD EPYC (CPU), temperature 0, seed 0, one request at a time. AST % (95% Wilson CI). Sets with fewer than 50 rows are directional only.

| set | n | base | adapter | merged |
|---|---|---|---|---|
| live_simple | 258 | 54.7 (48.6-60.6), 141/258 | 52.7 (46.6-58.7), 136/258 | 53.1 (47.0-59.1), 137/258 |
| live_multiple | 1053 | 41.4 (38.5-44.4), 436/1053 | 37.3 (34.5-40.3), 393/1053 | 38.9 (36.0-41.9), 410/1053 |
| live_parallel (directional) | 16 | 56.2 (33.2-76.9), 9/16 | 43.8 (23.1-66.8), 7/16 | 50.0 (28.0-72.0), 8/16 |
| live_parallel_multiple (directional) | 24 | 16.7 (6.7-35.9), 4/24 | 16.7 (6.7-35.9), 4/24 | 16.7 (6.7-35.9), 4/24 |
| live_irrelevance | 882 | 58.4 (55.1-61.6), 515/882 | 72.6 (69.5-75.4), 640/882 | 66.4 (63.3-69.5), 586/882 |

Paired flips against base (wrong to right / right to wrong) and exact McNemar p:

| set | adapter vs base | p | merged vs base | p |
|---|---|---|---|---|
| live_simple | +13 / -18 | 0.473 | +13 / -17 | 0.585 |
| live_multiple | +76 / -119 | 0.00254 | +79 / -105 | 0.065 |
| live_parallel | +0 / -2 | 0.5 | +0 / -1 | 1 |
| live_parallel_multiple | +0 / -0 | 1 | +0 / -0 | 1 |
| live_irrelevance | +173 / -48 | 8.99e-18 | +146 / -75 | 2.06e-06 |

Sensitivity: the same table without the live rows that share a function name or an 8-gram with a training row (listed in r0-live-overlap-ids.json):

| set | n | base | adapter | adapter vs base | p |
|---|---|---|---|---|---|
| live_simple | 249 | 53.4 | 51.4 | +13 / -18 | 0.473 |
| live_multiple | 983 | 41.0 | 36.8 | +71 / -112 | 0.003 |
| live_parallel | 14 | 50.0 | 35.7 | +0 / -2 | 0.5 |
| live_parallel_multiple | 19 | 5.3 | 5.3 | +0 / -0 | 1 |
| live_irrelevance | 805 | 58.8 | 72.5 | +156 / -45 | 1.54e-15 |
