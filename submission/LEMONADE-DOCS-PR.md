# Draft docs PR for lemonade-sdk/lemonade

Status: draft. Not opened, not pushed.

## Where it goes

File: `docs/guide/configuration/custom-models.md` (nav entry "Custom Models" in `mkdocs.yml`). The file already lists the `lora` checkpoint key in its "Supported checkpoint keys" table (added with PR 4204, merged 2026-11-18) but has no page that shows how to make and load an adapter. Place the new section as a level-2 heading before "## Share a Collection Between Machines". If the maintainers prefer a separate page, the same text works as `docs/guide/configuration/lora.md` with an entry under "Configuration" in `mkdocs.yml`.

This layout was read on GitHub with the API (read-only) on 5 December 2026.

## PR title

Document how to train and load a LoRA adapter

## PR body

Adds a section to `custom-models.md` that shows how to register a `llamacpp` model with a `lora` checkpoint, how to check that the adapter is applied, and where to get a GGUF adapter. The `lora` checkpoint key has existed since PR 4204; this adds the walk-through. Documentation only.

How the text was checked: the pull, load and chat-request steps were run on Lemonade 2026.49.0 (llama.cpp b12633 CPU backend) with a GGUF adapter, and the request returned parsed `tool_calls`. The Hugging Face checkpoint form is taken from the existing pull documentation and was not run for this adapter.

## Section text

### Train and load a LoRA adapter

A `llamacpp` model can carry a LoRA adapter as its `lora` checkpoint. Lemonade downloads the adapter next to the `main` checkpoint and starts llama-server with `--lora <path>`. The base weights are unchanged, so one base file can serve several tuned behaviours, each registered as its own model.

#### What you need

- A base model as a GGUF file.
- A LoRA adapter in GGUF format, trained for the same base model. An adapter only works with the architecture and weights it was trained against.
- Lemonade 2026.49.0 or a later release. An earlier release downloads the adapter and ignores it.
- The `llamacpp` recipe. The `rocmfpx`, `gufo` and `llamacpp-hrx` recipes download a `lora` checkpoint and do not apply it.

#### Make the adapter

Any tool that writes a GGUF LoRA adapter works. Two ways:

- Train with PEFT and convert the adapter with llama.cpp's `convert_lora_to_gguf.py`.
- Train with [Ferrotensor](https://github.com/puranikyashaswin/ferrotensor) and export the adapter without merging it into the base:

  ```bash
  ferrotensor finetune --model BASE_DIR --data train.jsonl --out outputs/run
  ferrotensor export-gguf --model BASE_DIR \
      --lora outputs/run/lora_adapters.safetensors --adapter-only --out adapter.gguf
  ```

An adapter is small: a rank-8 adapter on the attention projections of a 0.5B model is about 4 MB.

#### Register the model

Use the `lora` checkpoint type next to `main`:

```bash
lemonade pull user.MyTunedModel \
    --checkpoint main org/base-GGUF:Q4_K_M \
    --checkpoint lora org/adapter-GGUF:adapter.gguf \
    --recipe llamacpp
```

Or describe it in `user_models.json`:

```json
{
    "MyTunedModel": {
        "checkpoints": {
            "main": "org/base-GGUF:Q4_K_M",
            "lora": "org/adapter-GGUF:adapter.gguf"
        },
        "recipe": "llamacpp",
        "size": 0.5
    }
}
```

#### Load it and check that the adapter is applied

```bash
lemonade load user.MyTunedModel
```

Send the same request at temperature 0 to this model and to the base model registered without the `lora` checkpoint. If the replies are identical for a prompt your adapter should change, the adapter is not being applied; check the Lemonade version and the recipe.

Quantization: llama.cpp applies the adapter over whichever quantization of the base you load. An adapter is usually trained against higher-precision weights, so measure quality on your own prompts with the quantization you plan to ship.

To use a different adapter, register another model with its own `lora` checkpoint and load it. One model entry holds one adapter.

#### Example

An adapter made with Ferrotensor for Qwen2.5-0.5B-Instruct (Q4_K_M) makes the model answer in text more often when no tool applies, 58.4% to 72.6% on BFCL v3 live_irrelevance, at a cost on live_multiple (41.4% to 37.3%): TODO link to the entry repository.

## Notes for the maintainers

- Local file paths as checkpoints (`--checkpoint lora /path/adapter.gguf`) worked in 2026.49.0 in our runs. They are not in the section above because the existing pull documentation shows only repository checkpoints. Add them if you want them documented.
- "Lemonade 2026.49.0 or a later release" is the version we tested. If the first release with lora checkpoint support is earlier, replace it.
- "One model entry holds one adapter" is from our runs: each registered entry started llama-server with a single `--lora` flag. PR 4204 notes that llama-server accepts repeated `--lora` flags through `llamacpp_args`.
