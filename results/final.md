# Final BFCL v3 scores, Qwen2.5-0.5B-Instruct, Lemonade 2026.49.0 on AMD EPYC (CPU), temperature 0, full sets

AST % (95% Wilson CI) | api_valid %

| category | n | (a) base Q4_K_M | (b) base + adapter | (c) merged Q4_K_M |
|---|---|---|---|---|
| simple | 400 | 77.5 (73.2-81.3) / 98.5 | 74.0 (69.5-78.1) / 98.0 | 74.0 (69.5-78.1) / 98.2 |
| multiple | 200 | 76.0 (69.6-81.4) / 99.5 | 73.0 (66.5-78.7) / 97.0 | 75.0 (68.6-80.5) / 97.5 |
| parallel | 200 | 35.0 (28.7-41.8) / 98.5 | 45.0 (38.3-51.9) / 96.0 | 51.5 (44.6-58.3) / 97.5 |
| parallel_multiple | 200 | 44.0 (37.3-50.9) / 99.0 | 33.0 (26.9-39.8) / 99.0 | 36.5 (30.1-43.4) / 99.5 |
| irrelevance | 240 | 56.2 (49.9-62.4) / 56.2 | 76.2 (70.5-81.2) / 76.2 | 68.8 (62.6-74.3) / 68.8 |

Paired flips against (a): wrong->right / right->wrong, exact McNemar p

| category | b vs a | p | c vs a | p | c vs b | p |
|---|---|---|---|---|---|---|
| simple | +13 / -27 | 0.0385 | +14 / -28 | 0.0436 | +9 / -9 | 1 |
| multiple | +8 / -14 | 0.286 | +9 / -11 | 0.824 | +6 / -2 | 0.289 |
| parallel | +30 / -10 | 0.00222 | +40 / -7 | 1.07e-06 | +15 / -2 | 0.00235 |
| parallel_multiple | +11 / -33 | 0.00126 | +17 / -32 | 0.0444 | +12 / -5 | 0.143 |
| irrelevance | +56 / -8 | 5.56e-10 | +44 / -14 | 0.0001 | +0 / -18 | 7.63e-06 |

Decode speed, tok/s (mean of per-request llama-server rate, all categories pooled by category mean):

- (a) base Q4_K_M: 133.7
- (b) base Q4_K_M + adapter (Lemonade LoRA path): 122.7
- (c) merged Q4_K_M: 134.5
