# Freeze before the live test (round 2)

Committed before any BFCL v3 live row is scored by any model. Nothing below changes after live results exist.

## Winner
- Winner id: **R0** = the round 1 V2 adapter (3 epochs, lr 2e-4, rank 8, alpha 16, q/k/v/o, batch 2 x accumulation 4, seq-len 2048, 1,157 training rows, `train.nocall.jsonl`).
- Rule (declared in data/dev_slice.json and results/r2/slice.md before any R1 to R3 score existed): screen every candidate and the base on the fixed DEV slice (100 rows per category, seed 0). Eligible = no category more than 3 points below base. Among the eligible, highest mean gain over the five categories. None eligible = smallest worst-category loss, and the trade-off is reported.
- Slice result (AST %, gain over base in points; results/r2/slice.json):

  | category (n=100) | base | R0 | R1 | R2 | R3 (R1, 1 epoch) |
  |---|---|---|---|---|---|
  | simple | 84.0 | 82.0 (-2.0) | 79.0 (-5.0) | 78.0 (-6.0) | 80.0 (-4.0) |
  | multiple | 72.0 | 68.0 (-4.0) | 72.0 (+0.0) | 74.0 (+2.0) | 68.0 (-4.0) |
  | parallel | 39.0 | 51.0 (+12.0) | 41.0 (+2.0) | 44.0 (+5.0) | 27.0 (-12.0) |
  | parallel_multiple | 46.0 | 37.0 (-9.0) | 33.0 (-13.0) | 31.0 (-15.0) | 25.0 (-21.0) |
  | irrelevance | 64.0 | 79.0 (+15.0) | 83.0 (+19.0) | 80.0 (+16.0) | 82.0 (+18.0) |
  | mean gain | | +2.40 | +0.60 | +0.40 | -4.60 |
  | worst loss | | 9.0 | 13.0 | 15.0 | 21.0 |
  | eligible | | no | no | no | no |

- No candidate is eligible, so the rule picks the smallest worst-category loss: R0 (9.0 points, on parallel_multiple). The panel's data-shape change (cross-function rows, distractors, near-miss no-call rows, anchoring) did not beat round 1 on the slice.
- Full DEV for the winner: R0 was already scored on all 1,240 DEV rows in round 1 with the identical configuration (results/s3, results/final.md); it is not run again.
- Base and R0 slice scores are read from those round 1 rows (same ids, same scorer). R1, R2, R3 were scored on the box for this round (results/r2/slice-r*.jsonl).

## What ships
- Primary artifact: the **adapter GGUF** (`v2-adapter.gguf`), loaded by stock Lemonade 2026.49.0 over the untouched base Q4_K_M.
- Second row, reported and not chosen after seeing results: the merged Q4_K_M (`merged-v2-Q4_K_M.gguf`).
- Base row: Qwen2.5-0.5B-Instruct Q4_K_M.

## sha256 of every GGUF
| file | sha256 |
|---|---|
| Qwen2.5-0.5B-Instruct-Q4_K_M.gguf (base; rebuilt on the round 2 box, equal to round 1) | 085bf51ae556bc0a113ecf48e3c9d8af43dea21baab7da9b2cce14d0d3f7fdc5 |
| Qwen2.5-0.5B-Instruct-f16.gguf | 715753769e8243781cd4faaddae6315bfb6e0af0fc9f6d4a3ee0d53dc6d47c6c |
| v2-adapter.gguf (R0, primary) | 749ef880f532b092e6eb496890c6c44e7d93cffb235b4c0ad0bc48f964ff1cec |
| merged-v2-Q4_K_M.gguf (R0 merged, second row) | 2c1bb108f0ce574ade4d4399df4996d220b40ca5195f9c0306943fa3e28ec2b8 |
| r1-adapter.gguf (screened, not shipped) | b6367e92ccd8fcccd370c524aa518d02d6937b2b1d242538fe9a454d3ce9b652 |
| r2-adapter.gguf (screened, not shipped) | eec40ec8828393d4d5659c5c8e9b9b1437538cfb1d40a2e15504c00abac29fec |
| r1e1-adapter.gguf (R3, screened, not shipped) | 45856718a816afee4e14844a762b9a2007e76236233cad767c1dcdc70be625e3 |
| r2e1-adapter.gguf (trained, never scored) | de321587d6b2ae168b005fd0876c753cef5d946ad9b8d0deb925d507637c556a |

The merged file on the scoring box is the round 1 file uploaded from the Mac and checked against the sha256 above before use.

## Live test (once)
- Models: base, R0 adapter, R0 merged. Sets: BFCL v3 live_simple (258 rows), live_multiple (1,053), live_parallel (16), live_parallel_multiple (24), live_irrelevance (882); dataset revision 61fc0608cfd831fcfbbaa676ebdfef0ed963eeda.
- live_parallel and live_parallel_multiple have fewer than 50 rows and are marked directional.
- Through Lemonade 2026.49.0 on an AMD EPYC 9R14 CPU (llama.cpp b12633 CPU), one model loaded, `--workers 1`, temperature 0, seed 0, max_tokens 768, one request at a time, as in round 1.
- Statistics: AST % with 95 percent Wilson intervals, paired wrong/right flips against base, exact McNemar p (scripts/live_stats.py). No result is used to pick or change the winner.
- Training overlap, declared now: R0's training rows share a function name or an 8-gram with 163 live rows (live_simple 9, live_multiple 70, live_parallel 2, live_parallel_multiple 5, live_irrelevance 77; ids in results/r2/r0-live-overlap-ids.json, from results/r2/dedupe-r0-all10.json). The live table is reported on all rows and again without these rows.
- Also run once for the winner adapter: the 30 plain-chat prompts (scripts/chat30.py).

## Claim template (from PLAN-ROUND2.md, written before the live result)
"A small LoRA adapter, loaded as a GGUF by stock Lemonade on an AMD EPYC CPU, teaches Qwen2.5-0.5B when not to call a tool (+X on live_irrelevance, p=...), at a measured cost of Y on Z." The full table with the losses, the paired tests and the two-tier reproduce go with it. The text says "fixes tool calling" only if live supports it. A live category where the adapter is below base is reported as a loss.
