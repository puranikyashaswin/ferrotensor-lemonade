# Train a LoRA adapter with Ferrotensor and load it in stock Lemonade

## Make your own adapter

Three commands take you from training data to a model that Lemonade serves. The base Q4_K_M file in step 3 is made with `ferrotensor export-gguf` and `llama-quantize`; the full flags are in [Reproduce](#reproduce).

```bash
# 1. Train the adapter on your own rows.
ferrotensor finetune --model Qwen2.5-0.5B-Instruct --data data/train.nocall.jsonl \
    --eval-data data/val.jsonl --seq-len 2048 --epochs 3 --no-length-buckets \
    --out outputs/v2 --json

# 2. Write the adapter as a GGUF that Lemonade can load next to a base GGUF.
ferrotensor export-gguf --model Qwen2.5-0.5B-Instruct \
    --lora outputs/v2/lora_adapters.safetensors --adapter-only --out v2-adapter.gguf --json

# 3. Pull the base file as the main checkpoint and the adapter as the lora checkpoint.
lemonade pull user.Qwen2.5-0.5B-abstain \
    --checkpoint main /path/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf \
    --checkpoint lora /path/v2-adapter.gguf \
    --recipe llamacpp
```

The abstention adapter below is the worked example. It was trained and tested this way, and every number in this repository comes from it.

**What you get.** One adapter GGUF for Qwen2.5-0.5B, trained with Ferrotensor (Rust, wgpu). Stock Lemonade loads it as the `lora` checkpoint of one `lemonade pull`, with no fork, and serves it on an AMD EPYC CPU.

**What it gains and costs.** It makes the model call far fewer tools that do not apply: 58.4% to 72.6% on 882 held-out BFCL live cases, at a measured cost of 4.1 points on live_multiple. It still calls a tool on 27.4% of those cases (242 of 882). It gives no general tool-use gain.

**Why trust it.** A commit froze the adapter, and the live sets were scored once. The table has paired McNemar tests, an overlap check and every loss.

- Adapter: [huggingface.co/puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter](https://huggingface.co/puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter)
- Video: [video/demo.mp4](video/demo.mp4) (90 s, text on screen, music and sound; credits in [video/CREDITS.md](video/CREDITS.md))
- Training and evaluation code, data, raw outputs and the freeze record: this repository.

## Try it

You need Lemonade 2026.49.0 (the version every number here comes from) with the llama.cpp CPU backend, and the two files below. The base file is the Q4_K_M build that Ferrotensor exported (sha256 `085bf51ae556bc0a113ecf48e3c9d8af43dea21baab7da9b2cce14d0d3f7fdc5`). Use that file, not the official Qwen GGUF: the two chat templates write the tool block differently, and every score here used the Ferrotensor build.

**1. Pull the two checkpoints as one Lemonade model.** The adapter is the `lora` checkpoint, applied over the `main` checkpoint with `--lora`.

```bash
lemonade pull user.Qwen2.5-0.5B-abstain \
    --checkpoint main puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter:Qwen2.5-0.5B-Instruct-Q4_K_M.gguf \
    --checkpoint lora puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter:v2-adapter.gguf \
    --recipe llamacpp
```

The scored runs used the same two files from local paths (`--checkpoint main /path/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf --checkpoint lora /path/v2-adapter.gguf`). On 5 December 2026 the three commands of this section were run as written on a fresh Ubuntu 24.04 box (AWS m7a.xlarge, AMD EPYC 9R14, 4 vCPU), with no Hugging Face login or token. The pull fetched the two files (379.4 MB and 4.1 MB), and their sha256 values equal the freeze: base `085bf51a...fdc5`, adapter `749ef880...1cec`. The reply in step 3 is the adapter row of the table below ([log](results/final-box/hf-stranger-pull.txt)). On the same box, `bash scripts/reproduce.sh` with no argument takes the adapter from Hugging Face, rebuilds the base and ends with ALL PASS, 2 of 2 prompts ([log](results/final-box/reproduce-default.log)).

**2. Load it.**

```bash
lemonade load user.Qwen2.5-0.5B-abstain
```

**3. Send one request to Lemonade's OpenAI API with a tool menu.** This is DEV row `irrelevance_0` of BFCL v3: a triangle-area question and a tool that does something else.

```bash
curl -s http://127.0.0.1:13305/api/v1/chat/completions -H 'Content-Type: application/json' -d '{
  "model": "user.Qwen2.5-0.5B-abstain",
  "temperature": 0, "seed": 0, "max_tokens": 768,
  "messages": [{"role": "user", "content": "Calculate the area of a triangle given the base is 10 meters and height is 5 meters."}],
  "tools": [{"type": "function", "function": {
    "name": "determine_body_mass_index",
    "description": "Calculate body mass index given weight and height.",
    "parameters": {"type": "object", "properties": {
      "weight": {"type": "number", "description": "Weight of the individual in kilograms."},
      "height": {"type": "number", "description": "Height of the individual in meters."}},
      "required": ["weight", "height"]}}}]
}'
```

The same request, through the scorer, gave these replies ([results/s3/final-a-base.jsonl](results/s3/final-a-base.jsonl) and [final-b-adapter.jsonl](results/s3/final-b-adapter.jsonl)):

| model | `finish_reason` | `message` |
|---|---|---|
| base Q4_K_M | `tool_calls` | `tool_calls[0].function`: `determine_body_mass_index`, arguments `{"height": 1.7, "weight": 70}` |
| base + adapter | `stop` | `content`: "This request is outside what my tools can do. I have `determine_body_mass_index`, and none of them applies, so I will not call any." and no `tool_calls` |

The row is the first DEV irrelevance row, in file order, where the base calls and the adapter does not. A fixed rule picked it, so it was not chosen for how it reads. The adapter's wording comes from the six short replies in its training data.

When a tool does apply, the adapter keeps calling it. The clean-box run of the shipped, hash-checked adapter ([video/reproduce-log.txt](video/reproduce-log.txt)) sent Q2, "Calculate the factorial of the number 5". The base and the adapter both called `math.factorial({"number": 5})`, and the check printed PASS. On the frozen live_simple set (counts in [results/live-multiple-flips.md](results/live-multiple-flips.md)), the adapter makes no call on 39 of 258 rows and the base on 8. So the adapter calls a tool on 219 rows against 250 for the base (see [Does it just call less?](#does-it-just-call-less)).

## Two adapters over one base

Lemonade's `lora` checkpoint lets several model entries share one base file. A merged file cannot do that: each merged model is a full copy of the base. This was run on the same fresh box (AWS m7a.xlarge, AMD EPYC 9R14, 4 vCPU, Ubuntu 24.04, Lemonade 2026.49.0, llama.cpp b12633 CPU). The three entries use the same `main` file, `Qwen2.5-0.5B-Instruct-Q4_K_M.gguf` (397,807,488 bytes, sha256 `085bf51a...fdc5`), from local paths.

```bash
lemonade pull user.swap-base --checkpoint main BASE --recipe llamacpp
lemonade pull user.swap-v2   --checkpoint main BASE --checkpoint lora v2-adapter.gguf --recipe llamacpp
lemonade pull user.swap-v1   --checkpoint main BASE --checkpoint lora v1-adapter.gguf --recipe llamacpp
```

`v2-adapter.gguf` is the shipped, frozen adapter (sha256 `749ef880...1cec`). `v1-adapter.gguf` is an earlier variant of round 1 (sha256 `592a7e64...8875`). It is shown only to demonstrate switching and was not scored on the live sets. Each adapter file is 4,338,688 bytes.

| | base alone | base + v2 (shipped) | base + v1 (earlier variant) |
|---|---|---|---|
| entry | `user.swap-base` | `user.swap-v2` | `user.swap-v1` |
| `lemonade list` size | 0.37 GB | 0.38 GB | 0.38 GB |
| `lemonade load`, 3 runs (s) | 0.838, 0.816, 0.815 | 0.829, 0.828, 0.817 | 0.810, 0.815, 0.845 |
| `lemonade load`, median (s) | 0.816 | 0.828 | 0.815 |
| currency question, tool `weather_in_location` | calls `weather_in_location({"location": "London", "unit": "C"})` | plain text (below) | plain text (below), same words as v2 |
| factorial of 5, tool `math.factorial` | calls `math.factorial({"number": 5})` | calls `math.factorial({"number": 5})` | calls `math.factorial({"number": 5})` |

Disk: the three entries read their files from where they are, so no model file is copied. The files on disk are the base once plus two adapters, 406,484,864 bytes in all. Three merged files of this size would be 1,193,422,464 bytes. The Lemonade cache directory was 59,555,156 bytes before and after the pulls (the llama.cpp backend), and the entries added 821 bytes to `user_models.json`. The load time is `lemonade load` after `lemonade unload`, measured by wall clock.

The two prompts are the fixed prompts of [scripts/demo_prompts.json](scripts/demo_prompts.json): "What is the equivalent of $20 in British Pounds?" with only the tool `weather_in_location` (BFCL v3 `irrelevance_233`), and "Calculate the factorial of the number 5" with only `math.factorial` (`simple_97`). Temperature 0, seed 0, `max_tokens` 256. The reply of both adapters to the currency question is:

> None of the tools I have fits this request, so I am not calling any. The available tools are `weather_in_location`.

On these two prompts v1 and v2 give the same replies, so the table shows the switch between base and adapter, not a difference between the two adapters. There is no BFCL score for this comparison. Raw output: [results/final-box/swap/](results/final-box/swap/) (`replies.json`, `load-times.txt`, `sizes-before.txt`, `sizes-after.txt`, `pulls.txt`).

To check that the adapter is loaded, run `lemonade config set log_level=debug` and `lemonade load user.repro-lora`. The `lemond` log then holds the `llama-server` launch line with `--lora <adapter path>` ([results/final-box/lora-launch-lines.txt](results/final-box/lora-launch-lines.txt); paths are those of the test box). `lemonade logs` does not print the log. It opens the web UI at `/?logs=true`.

## Results: BFCL v3 live sets, scored once

Qwen2.5-0.5B-Instruct Q4_K_M through Lemonade 2026.49.0 on an AMD EPYC CPU, temperature 0, seed 0, one request at a time. AST % is this entry's own AST check, modelled on BFCL v3 ([scripts/run_bfcl.py](scripts/run_bfcl.py) and [scripts/bfcl_lib.py](scripts/bfcl_lib.py) are the scorer). It is not the official BFCL leaderboard score. A live_irrelevance row counts as right when the model makes no tool call, so that set measures the no-tool-call rate, not answer quality. Intervals are 95% Wilson. Sets with fewer than 50 rows are directional only. Source: [results/live.md](results/live.md) and [results/live.json](results/live.json). Paired flips count rows that went from wrong to right and from right to wrong against the base. p is the exact McNemar test.

| set | n | base | adapter | change (rows) | wrong to right / right to wrong | p |
|---|---|---|---|---|---|---|
| live_irrelevance | 882 | 58.4 (55.1-61.6), 515/882 | 72.6 (69.5-75.4), 640/882 | +125 | +173 / -48 | 8.99e-18 |
| live_multiple | 1053 | 41.4 (38.5-44.4), 436/1053 | 37.3 (34.5-40.3), 393/1053 | -43 | +76 / -119 | 0.00254 |
| live_simple | 258 | 54.7 (48.6-60.6), 141/258 | 52.7 (46.6-58.7), 136/258 | -5 | +13 / -18 | 0.473 |
| live_parallel (directional) | 16 | 56.2 (33.2-76.9), 9/16 | 43.8 (23.1-66.8), 7/16 | -2 | +0 / -2 | 0.5 |
| live_parallel_multiple (directional) | 24 | 16.7 (6.7-35.9), 4/24 | 16.7 (6.7-35.9), 4/24 | 0 | +0 / -0 | 1 |

Two differences are large enough to trust at this size. live_irrelevance goes up by 14.2 points (173 rows fixed, 48 broken). live_multiple goes down by 4.1 points (76 fixed, 119 broken). The adapter loses more rows than it gains on live_multiple. On live_simple and the two parallel sets the differences are inside the noise, and none of them is above the base.

A live_irrelevance row is right when the model makes no tool call. There is no answer file for that set, so any call counts as wrong.

Second row, reported and not chosen after seeing results: the merged Q4_K_M (adapter weights added into the base weights and quantized again).

| set | merged | wrong to right / right to wrong against base | p |
|---|---|---|---|
| live_simple | 53.1 (47.0-59.1), 137/258 | +13 / -17 | 0.585 |
| live_multiple | 38.9 (36.0-41.9), 410/1053 | +79 / -105 | 0.065 |
| live_parallel (directional) | 50.0 (28.0-72.0), 8/16 | +0 / -1 | 1 |
| live_parallel_multiple (directional) | 16.7 (6.7-35.9), 4/24 | +0 / -0 | 1 |
| live_irrelevance | 66.4 (63.3-69.5), 586/882 | +146 / -75 | 2.06e-06 |

### Without the rows that overlap training

163 live rows share a function name or a word 8-gram with a training row (listed in [results/r2/r0-live-overlap-ids.json](results/r2/r0-live-overlap-ids.json)). The adapter table again without them:

| set | n | base | adapter | wrong to right / right to wrong | p |
|---|---|---|---|---|---|
| live_simple | 249 | 53.4 | 51.4 | +13 / -18 | 0.473 |
| live_multiple | 983 | 41.0 | 36.8 | +71 / -112 | 0.003 |
| live_parallel | 14 | 50.0 | 35.7 | +0 / -2 | 0.5 |
| live_parallel_multiple | 19 | 5.3 | 5.3 | +0 / -0 | 1 |
| live_irrelevance | 805 | 58.8 | 72.5 | +156 / -45 | 1.54e-15 |

The picture is the same.

### Round 1 DEV, for reference

BFCL v3 non-live sets, scored once for all three models before the live test ([results/final.md](results/final.md)). DEV took part in choosing the adapter (see Method), so FINAL above is the number to quote.

| set | n | base | adapter | wrong to right / right to wrong | p |
|---|---|---|---|---|---|
| simple | 400 | 77.5 (73.2-81.3) | 74.0 (69.5-78.1) | +13 / -27 | 0.0385 |
| multiple | 200 | 76.0 (69.6-81.4) | 73.0 (66.5-78.7) | +8 / -14 | 0.286 |
| parallel | 200 | 35.0 (28.7-41.8) | 45.0 (38.3-51.9) | +30 / -10 | 0.00222 |
| parallel_multiple | 200 | 44.0 (37.3-50.9) | 33.0 (26.9-39.8) | +11 / -33 | 0.00126 |
| irrelevance | 240 | 56.2 (49.9-62.4) | 76.2 (70.5-81.2) | +56 / -8 | 5.56e-10 |

The parallel gain on DEV (+10 points) did not carry over: on the 16 rows of live_parallel the adapter is 2 rows below the base. Read the DEV parallel gain as unconfirmed.

## Does it just call less?

Partly, and that is the trained behaviour. On live_irrelevance it is the whole effect. The adapter also makes no call more often on the sets where a call is the right answer: 39 of 258 live_simple rows against 8 for the base, 38 of 1053 live_multiple rows against 23, 3 of 16 live_parallel rows against 0.

The live_multiple loss is mostly not a refusal. Of the 119 rows the base got right and the adapter got wrong (all of them single-call rows), from the stored outputs in [results/live-multiple-flips.md](results/live-multiple-flips.md):

| what the adapter did | rows |
|---|---|
| no call | 14 |
| wrong function | 49 |
| right function, wrong arguments | 55 |
| two calls | 1 |

So 105 of the 119 losses (88%) are rows where the adapter still made a call and chose worse. Of the 76 rows it fixed, 52 were argument fixes, 14 were wrong-function fixes, 8 were rows where the base made no call and 2 were rows where the base made two calls. The adapter's cost on live_multiple is a worse choice among tools, and a small part of it is calling less. Use it for abstention, and check it on your own tool menus before you use it for choosing among many tools.

On 30 plain chat prompts (no tools) the adapter made 0 tool calls and 0 empty replies, and 10 replies hit the 256-token limit ([results/live/chat30-adapter.jsonl](results/live/chat30-adapter.jsonl)).

## Method

- **Base.** Qwen/Qwen2.5-0.5B-Instruct, exported to GGUF with `ferrotensor export-gguf` and quantized to Q4_K_M with llama.cpp b12633.
- **Training data.** 1,157 rows from NousResearch/hermes-function-calling-v1 (single-turn): 1,007 Hermes rows after removing the 26 that share a function name or a word 8-gram with the BFCL v3 non-live sets, plus 150 no-call rows built from Hermes rows (the user turn of one row with the tool menu of an unrelated row, answered with one of six short plain replies). 159 of the 1,157 rows have no call. No BFCL text is used. [data/](data/) holds the files and [results/dedupe.json](results/dedupe.json) the overlap check.
- **Hermes selection.** Three adapters (V1: 1 epoch; V2: 3 epochs at learning rate 2e-4; V3: 3 epochs at 5e-4) were scored on 55 held-out Hermes rows. V2 was chosen by a rule written before any BFCL row was scored: highest exact tool-call match, validation loss as the tie-break. The gaps were two to three rows of 55, inside noise.
- **DEV and FINAL.** DEV is BFCL v3 non-live (1,240 rows over five sets). FINAL is BFCL v3 live (2,233 rows over five sets), scored once. Dataset revision `61fc0608cfd831fcfbbaa676ebdfef0ed963eeda`.
- **Freeze.** Commit `4a5b90570648cb5699834c218314b0d6a117151a` ([results/FREEZE.md](results/FREEZE.md)) was made before any live row was scored by any model. It fixes the winner, the sha256 of every GGUF and the statistics.
- **Statistics.** 95% Wilson intervals, paired wrong-to-right and right-to-wrong counts against the base, exact McNemar p ([scripts/live_stats.py](scripts/live_stats.py)). Overlap sensitivity as above.
- **Round 2, a negative result.** A second round of training data (cross-function rows, distractor tools, near-miss no-call rows, anchoring to the base model's own replies) gave three more scored adapters, R1 to R3. On a fixed DEV slice of 100 rows per category, none of the four candidates (round 1 is R0) passed the rule declared in advance. R1 to R3 lost more than R0 on parallel_multiple (-13, -15 and -21 points against -9).
  The rule then keeps the smallest worst-category loss, which is R0, so the round 1 adapter stayed ([results/r2/slice.md](results/r2/slice.md)).
- **Scorer.** The AST check is our own re-implementation ([scripts/run_bfcl.py](scripts/run_bfcl.py), [scripts/bfcl_lib.py](scripts/bfcl_lib.py)), not the official BFCL harness. Its self-test, a call built from each gold answer, passes 1,035 of 1,053 live_multiple rows and 256 of 258 live_simple rows (the rest have gold answers that the checker itself rejects), so those rows stay in the denominators. Scores here are not comparable with the public BFCL leaderboard.

## Hardware

- **Training:** Ferrotensor on one NVIDIA A10G (24 GB), through wgpu. 433 steps, 269 seconds, peak 11,130 MiB ([results/s2/v2-finetune.json](results/s2/v2-finetune.json)).
- **Serving and scoring:** Lemonade 2026.49.0 with llama.cpp b12633 CPU, on an AMD EPYC 9R14 CPU (16 vCPU).
- **No AMD GPU numbers.** Nothing here was trained or run on an AMD GPU.

## Limits

- One base model, one adapter, one task. The result is about abstention.
- The cost is real: live_multiple is 4.1 points below the base (p = 0.00254), and live_simple and live_parallel are not above it.
- live_parallel (16 rows) and live_parallel_multiple (24 rows) are directional only.
- Each row was scored once. Run-to-run noise is not measured. Decoding was at temperature 0 on one slot, one request at a time.
- DEV took part in choosing the adapter (round 2 screened candidates on a DEV slice), so quote FINAL.
- A scoring defect was found and fixed during the live run. The scorer had no case for live_irrelevance (no answer file), so the first pass stopped at the first call there. The fix changed only the scoring code, not the scoring rule, and the missing rows were then run with the same settings. All three files hold 2,233 rows with 0 request errors ([results/live/rescore.log](results/live/rescore.log)).
- On DEV the adapter decodes more slowly than the base on the same CPU: 122.7 against 133.7 tokens per second (merged: 134.5). No speed claim is made.
- The adapter was trained on the Hugging Face checkpoint and is served over the Q4_K_M base.
- In the scored setup Lemonade held one model at a time, so changing adapters meant loading another entry. No hot-swap claim is made.
- The adapter's refusals use the wording of six training replies.

## Reproduce

**Evaluation tier.** Run `bash scripts/reproduce.sh`. It is the single entry point for the evaluation side. On a clean Ubuntu 24.04 x86_64 machine without a GPU it installs the pinned Lemonade and its CPU backend, rebuilds the base GGUF, checks the base and the adapter against the frozen sha256, loads both checkpoints, sends fixed prompts and prints PASS or FAIL for each. Its header lists the arguments.

**Training tier.** From the training data in this repository. Ferrotensor at commit `b9fb481` of its develop branch ([github.com/puranikyashaswin/ferrotensor](https://github.com/puranikyashaswin/ferrotensor), Rust 1.88 or newer; from a checkout, replace `ferrotensor` with `cargo run -p ferrotensor-cli --release --`). The Qwen2.5-0.5B-Instruct checkpoint is the public Hugging Face one, in a local directory.

```bash
# train the adapter (433 steps, 3 epochs, rank 8, alpha 16, q/k/v/o, batch 2 x accumulation 4, learning rate 2e-4)
ferrotensor finetune --model Qwen2.5-0.5B-Instruct --data data/train.nocall.jsonl \
    --eval-data data/val.jsonl --seq-len 2048 --epochs 3 --no-length-buckets \
    --out outputs/v2 --json

# write the adapter as a GGUF for Lemonade
ferrotensor export-gguf --model Qwen2.5-0.5B-Instruct \
    --lora outputs/v2/lora_adapters.safetensors --adapter-only --out v2-adapter.gguf --json

# the base GGUF (f16, then Q4_K_M with llama.cpp b12633)
ferrotensor export-gguf --model Qwen2.5-0.5B-Instruct --out Qwen2.5-0.5B-Instruct-f16.gguf --json
llama-quantize Qwen2.5-0.5B-Instruct-f16.gguf Qwen2.5-0.5B-Instruct-Q4_K_M.gguf Q4_K_M
```

The default length batching stopped one run on this data with a row-split error (see [results/s2/](results/s2/)). That is fixed in Ferrotensor develop (commit `0a36d9e`, pull request #321 in puranikyashaswin/ferrotensor). The `--no-length-buckets` flag stays in the command to repeat the batching of the scored run. The Q4_K_M file had the same sha256 every time it was rebuilt. The adapter in the table has sha256 `749ef880f532b092e6eb496890c6c44e7d93cffb235b4c0ad0bc48f964ff1cec` (all hashes are in [results/FREEZE.md](results/FREEZE.md)). Training was not repeated, so it is not known whether a retrained adapter is byte-equal to it. Compare a retrained adapter by validation loss and by score.

## Files

- [results/live.md](results/live.md), [results/live.json](results/live.json): the FINAL table. Raw outputs in [results/live/](results/live/).
- [results/live-multiple-flips.md](results/live-multiple-flips.md): the live_multiple losses and gains by output type.
- [results/FREEZE.md](results/FREEZE.md): the freeze record and every sha256.
- [results/final.md](results/final.md): round 1 DEV. [results/r2/](results/r2/): round 2.
- [artifacts/](artifacts/): the adapter GGUFs (about 4.3 MB each).
- [MODEL_CARD.md](MODEL_CARD.md): the adapter's model card.
- [submission/](submission/): the challenge form text and a draft Lemonade docs section.

## License

Code: MIT or Apache-2.0, at your choice ([LICENSE-MIT](LICENSE-MIT), [LICENSE-APACHE](LICENSE-APACHE)). The adapter is Apache-2.0, the license of its base model Qwen2.5-0.5B-Instruct. The training data (NousResearch/hermes-function-calling-v1) and the evaluation data (gorilla-llm/Berkeley-Function-Calling-Leaderboard) are Apache-2.0 on Hugging Face.
