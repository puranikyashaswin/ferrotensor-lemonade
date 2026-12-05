---
license: apache-2.0
base_model: Qwen/Qwen2.5-0.5B-Instruct
base_model_relation: adapter
library_name: gguf
pipeline_tag: text-generation
language:
  - en
datasets:
  - NousResearch/hermes-function-calling-v1
tags:
  - gguf
  - lora
  - adapter
  - tool-calling
  - function-calling
  - lemonade
  - llama.cpp
  - ferrotensor
  - qwen2.5
---

# Qwen2.5-0.5B-Instruct tool-call abstention adapter (GGUF LoRA)

A LoRA adapter in GGUF format for Qwen2.5-0.5B-Instruct. It makes the model more likely to answer in plain text when none of the tools in the request applies. Stock Lemonade 2026.49.0 loads it as the `lora` checkpoint over the Q4_K_M base. It was trained with [Ferrotensor](https://github.com/puranikyashaswin/ferrotensor).

On 882 held-out BFCL v3 live_irrelevance cases the model makes no tool call on 72.6% of them with the adapter, against 58.4% without it. The adapter costs 4.1 points on live_multiple (37.3% against 41.4%). The full results, code and raw outputs are in the entry repository: https://github.com/puranikyashaswin/ferrotensor-lemonade

## Files

| file | what | sha256 |
|---|---|---|
| `v2-adapter.gguf` | the adapter (rank 8, alpha 16, q/k/v/o, f32, 4,338,688 bytes) | `749ef880f532b092e6eb496890c6c44e7d93cffb235b4c0ad0bc48f964ff1cec` |
| `Qwen2.5-0.5B-Instruct-Q4_K_M.gguf` | the base it was scored with (Ferrotensor export, llama.cpp b12633 quantizer) | `085bf51ae556bc0a113ecf48e3c9d8af43dea21baab7da9b2cce14d0d3f7fdc5` |

Use this base file. The official Qwen GGUF writes the tool block of its chat template differently, and every score below used this file.

## How to use it in Lemonade

```bash
lemonade pull user.Qwen2.5-0.5B-abstain \
    --checkpoint main puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter:Qwen2.5-0.5B-Instruct-Q4_K_M.gguf \
    --checkpoint lora puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter:v2-adapter.gguf \
    --recipe llamacpp
lemonade load user.Qwen2.5-0.5B-abstain
```

Then send a chat request with `tools` to Lemonade's OpenAI API (`/api/v1/chat/completions`). Lemonade starts llama.cpp with `--lora` and the `--jinja` chat template, and returns parsed `tool_calls` when the model calls a tool. llama.cpp's `--lora` option loads the same adapter file outside Lemonade.

## Intended use

- Abstaining from tool calls that do not apply: requests where no tool in the menu fits, and a call would be wrong.
- Small local models on CPU, served by Lemonade, where a wrong tool call costs more than no call.
- Research on how a small adapter changes a model's tool-calling behaviour.

## Out-of-scope use

- Choosing among many tools. On live_multiple (one correct function among several) the adapter is worse than the base.
- Parallel or multi-call requests. The live sets for these are small (16 and 24 rows) and give no evidence that the adapter helps.
- Any use that needs every request with no fitting tool to be refused. The adapter still makes a call on 27.4% of live_irrelevance cases.
- Other base models or other quantizations. The adapter was trained on Qwen2.5-0.5B-Instruct and scored over its Q4_K_M build only.
- Safety filtering. This is not a safety or refusal model.

## Results

BFCL v3 live sets, scored once, after the adapter was frozen (commit `4a5b90570648cb5699834c218314b0d6a117151a`). Lemonade 2026.49.0, llama.cpp b12633 CPU, AMD EPYC 9R14 CPU, temperature 0, seed 0, one request at a time. AST % is this entry's own AST check, modelled on BFCL v3 (scripts/run_bfcl.py and scripts/bfcl_lib.py), not the official BFCL leaderboard score, so the scores do not compare with the public leaderboard. A live_irrelevance row counts as right when the model makes no tool call, so that set measures the no-tool-call rate, not answer quality. Intervals are 95% Wilson. Sets with fewer than 50 rows are directional only.

| set | n | base | adapter | wrong to right / right to wrong | p (exact McNemar) |
|---|---|---|---|---|---|
| live_irrelevance | 882 | 58.4 (55.1-61.6) | 72.6 (69.5-75.4) | +173 / -48 | 8.99e-18 |
| live_multiple | 1053 | 41.4 (38.5-44.4) | 37.3 (34.5-40.3) | +76 / -119 | 0.00254 |
| live_simple | 258 | 54.7 (48.6-60.6) | 52.7 (46.6-58.7) | +13 / -18 | 0.473 |
| live_parallel (directional) | 16 | 56.2 (33.2-76.9) | 43.8 (23.1-66.8) | +0 / -2 | 0.5 |
| live_parallel_multiple (directional) | 24 | 16.7 (6.7-35.9) | 16.7 (6.7-35.9) | +0 / -0 | 1 |

A live_irrelevance row is right when the model makes no tool call.

Without the 163 live rows that share a function name or an 8-gram with a training row: live_multiple 41.0 to 36.8 (+71 / -112, p 0.003) and live_irrelevance 58.8 to 72.5 (+156 / -45, p 1.54e-15).

### The live_multiple cost

The adapter fixes 76 rows and breaks 119. The 119 broken rows, by what the adapter output (all have one gold call):

| adapter output | rows |
|---|---|
| no call | 14 |
| wrong function | 49 |
| right function, wrong arguments | 55 |
| two calls | 1 |

On 105 of the 119 losses the adapter still made a call: wrong function 49, wrong arguments 55, two calls 1. On 14 it made no call. Refusal is the smaller part. The adapter does call less: on live_multiple it makes no call on 38 of 1053 rows (base: 23), and on live_simple on 39 of 258 rows (base: 8).

## Training

- Data: 1,157 rows. 1,007 from NousResearch/hermes-function-calling-v1 (single-turn, tool calls in Qwen2.5's `<tool_call>` format, rows that overlap BFCL v3 non-live sets removed), and 150 no-call rows made from Hermes rows (the user turn of one row with the tool menu of an unrelated row, answered with one of six short plain replies). 159 rows have no call.
- Method: LoRA, rank 8, alpha 16, on q/k/v/o projections, 3 epochs at learning rate 2e-4, batch 2 with 4 accumulation steps, sequence length 2048, 433 steps. Loss on response tokens only.
- Hardware: one NVIDIA A10G (24 GB), through Ferrotensor (wgpu), 269 seconds, peak 11,130 MiB.
- Selection: one of three adapters, chosen on 55 held-out Hermes rows by a rule fixed before any BFCL row was scored. The gaps were two to three rows of 55, inside noise.
- Exact commands: see the Reproduce section of the entry repository.

## Limitations

- No AMD GPU numbers. Everything was served and scored on a CPU.
- Each row was scored once; run-to-run noise is not measured.
- The adapter's refusals use the wording of six training replies.
- On the round 1 DEV sets (BFCL v3 non-live) the adapter decodes at 122.7 tokens per second against 133.7 for the base on the same CPU.
- Trained on the Hugging Face checkpoint and served over the Q4_K_M base.

## License

Apache-2.0, the license of the base model Qwen/Qwen2.5-0.5B-Instruct (checked on its Hugging Face page). The training data and the BFCL evaluation data are Apache-2.0 on Hugging Face.
