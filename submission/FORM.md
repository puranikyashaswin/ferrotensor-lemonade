# Challenge form: short answers

Placeholders marked TODO are filled in after the upload and the video. Nothing here has been submitted.

## Project name

Ferrotensor adapter for Lemonade: tool-call abstention on Qwen2.5-0.5B

## One-line summary

One LoRA adapter GGUF, trained with a Rust/wgpu trainer and loaded by stock Lemonade on an AMD EPYC CPU, makes Qwen2.5-0.5B call far fewer tools that do not apply: 58.4% to 72.6% on 882 held-out BFCL live cases, at a measured cost of 4.1 points on live_multiple. The scores come from the entry's own AST check, modelled on BFCL v3 (the scorer is in scripts/), not the official BFCL leaderboard score, and live_irrelevance measures the no-tool-call rate, not answer quality.

## Description (under 200 words)

Lemonade can load a LoRA adapter as a second checkpoint next to a base GGUF. This entry uses that path for a task that small models get wrong: knowing when not to call a tool. The adapter was trained with Ferrotensor, a Rust training framework that runs on wgpu, on 1,157 function-calling rows. It loads into stock Lemonade 2026.49.0 over the Qwen2.5-0.5B-Instruct Q4_K_M file, with no fork.

On 882 held-out BFCL v3 live_irrelevance cases, the share with no tool call goes from 58.4% to 72.6% (p = 8.99e-18). The cost is on live_multiple, where accuracy goes from 41.4% to 37.3% (p = 0.00254). live_simple and the two small parallel sets show no difference we can separate from noise. All numbers come from one frozen run on an AMD EPYC CPU, scored once, with paired tests and a table of every loss. The repository holds the adapter, the data, the raw outputs and a one-command reproduce script. Training ran on an NVIDIA A10G. Nothing was run on an AMD GPU.

## How it uses Lemonade

- Lemonade 2026.49.0 serves every model, on its llama.cpp b12633 CPU backend, on an AMD EPYC 9R14 CPU.
- The adapter is the `lora` checkpoint of one `lemonade pull`, over the Q4_K_M base as the `main` checkpoint. No fork and no patch.
- Requests go through Lemonade's OpenAI API with `tools`, and every score is read from Lemonade's parsed `tool_calls`.
- A draft docs section for the lemonade-sdk repository, "Train and load a LoRA adapter", is in `submission/LEMONADE-DOCS-PR.md`.

## How it fits the judging criteria

- Community impact: any Lemonade user can train an adapter with Ferrotensor and load it next to an unchanged base GGUF, with one `lemonade pull` that has a `main` and a `lora` checkpoint. This adapter is tested on the exact Qwen2.5-0.5B Q4_K_M file and Lemonade 2026.49.0 named in the README, and `scripts/reproduce.sh` checks it on a clean machine without a GPU.
- Technical depth: the adapter was frozen by commit before the test, the live sets were scored once, and the report has paired flips, exact McNemar tests, a check without the rows that overlap training, and every loss.
- Creativity: what gets shared is the small adapter file, and the base model stays as it is. The trainer runs on Vulkan, Metal and DX12 through wgpu; Ferrotensor's CI tests all three. No AMD GPU was tested.

## Hardware, stated plainly

Trained with Ferrotensor on an NVIDIA A10G. Served and scored by Lemonade on an AMD EPYC 9R14 CPU. No AMD GPU numbers.

## License

Code: MIT or Apache-2.0. Adapter: Apache-2.0 (the license of its base model).

## Links

- Entry repository: https://github.com/puranikyashaswin/ferrotensor-lemonade
- Adapter on Hugging Face: https://huggingface.co/puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter
- Video: https://github.com/puranikyashaswin/ferrotensor-lemonade/blob/main/video/demo.mp4
- Results table: `results/live.md` in the repository
- Docs pull request to lemonade-sdk: TODO URL
