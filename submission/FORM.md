# Challenge form: short answers

Placeholders marked TODO are filled in after the upload and the video. Nothing here has been submitted.

## Project name

Train a LoRA adapter with Ferrotensor and load it in stock Lemonade

## One-line summary

Three commands take training data to a LoRA adapter that stock Lemonade 2026.49.0 serves next to an unchanged base GGUF. In the worked example, a 0.5B model makes no tool call on 72.6% of 882 BFCL live_irrelevance cases, up from 58.4%, and loses 4.1 points on live_multiple.

## Description (under 200 words)

Three commands take training data to a model that Lemonade serves. `ferrotensor finetune` trains a LoRA adapter. `ferrotensor export-gguf --adapter-only` writes it as a GGUF. One `lemonade pull` registers it as the `lora` checkpoint next to the unchanged base GGUF. Stock Lemonade 2026.49.0 loads it with no fork and no patch.

The worked example teaches Qwen2.5-0.5B-Instruct (Q4_K_M) to hold back when no tool applies. It was trained on 1,157 function-calling rows. On 882 live_irrelevance cases, which were not used for selection, the share with no tool call goes from 58.4% to 72.6% (p = 8.99e-18). The cost is on live_multiple, where accuracy goes from 41.4% to 37.3% (p = 0.00254). The adapter gives no general tool-use gain, and it still calls a tool on 27.4% of the live_irrelevance cases. The result holds with the 163 rows that overlap training removed.

The scores come from the entry's own AST check, modelled on BFCL v3. They are not official BFCL leaderboard scores. live_irrelevance measures the no-tool-call rate, not answer quality. All numbers come from one frozen run, scored once.

Hardware: trained on an NVIDIA A10G. Lemonade served the model on an AMD EPYC CPU. No AMD GPU numbers.

## How it uses Lemonade

- Lemonade 2026.49.0 serves every model, on its llama.cpp b12633 CPU backend, on an AMD EPYC 9R14 CPU.
- The adapter is the `lora` checkpoint of one `lemonade pull`, over the Q4_K_M base as the `main` checkpoint. No fork and no patch.
- Requests go through Lemonade's OpenAI API with `tools`, and the entry's scorer checks Lemonade's parsed `tool_calls`.
- A docs section for the lemonade-sdk repository, "Load a LoRA Adapter", is open as TODO PR link.

## How it fits the judging criteria

- Community impact: a Lemonade user can train an adapter with Ferrotensor and load it next to an unchanged base GGUF, with one `lemonade pull` that has a `main` and a `lora` checkpoint. This adapter is tested on the exact Qwen2.5-0.5B Q4_K_M file and Lemonade 2026.49.0 named in the README, and `scripts/reproduce.sh` checks it on a clean machine without a GPU.
- Technical depth: the adapter was frozen by commit before the test, the live sets were scored once, and the report has paired flips, exact McNemar tests, a check without the rows that overlap training, and every loss.
- Creativity: users can share the 4 MB adapter without passing around the base GGUF. The trainer runs on Vulkan, Metal and DX12 through wgpu; its GPU kernels run in CI on Metal, and on Vulkan and DX12 through software adapters. No AMD GPU was tested.

## Hardware, stated plainly

Trained with Ferrotensor on an NVIDIA A10G. Lemonade served the model on an AMD EPYC 9R14 CPU. No AMD GPU numbers.

## License

Code: MIT or Apache-2.0. Adapter: Apache-2.0 (the license of its base model).

## Links

- Entry repository: https://github.com/puranikyashaswin/ferrotensor-lemonade
- Adapter on Hugging Face: https://huggingface.co/puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter
- Video: https://github.com/puranikyashaswin/ferrotensor-lemonade/blob/main/video/demo.mp4
- Results table: `results/live.md` in the repository
- Docs pull request to lemonade-sdk: TODO URL
- Two adapters over one base: https://github.com/puranikyashaswin/ferrotensor-lemonade#two-adapters-over-one-base
