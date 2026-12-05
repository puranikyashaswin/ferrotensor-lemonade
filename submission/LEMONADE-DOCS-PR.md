# Draft docs PR for lemonade-sdk/lemonade

Status: draft. Not opened, not pushed. The section is also committed locally on branch `docs/lora-adapters` of a clone at `~/Documents/github/lemonade-docs`.

Two markers stay in the text until the clean-box run is done: `VERIFY-AFTER-BOX` (the pull from Hugging Face) and the "How the text was checked" paragraph of the PR body. Remove the markers before the PR is opened.

## Where it goes

File: `docs/guide/configuration/custom-models.md` (nav entry "Custom Models" in `mkdocs.yml`). The file already lists the `lora` checkpoint key in its "Supported checkpoint keys" table (added with PR 4204, merged 2026-11-18) but has no section that shows how to make and load an adapter. The new section is a level-2 heading before "## Share a Collection Between Machines".

This layout was read from a clone of `main` on 5 December 2026.

## PR title

Document loading a LoRA adapter as a second checkpoint

## PR body

Adds a section to `custom-models.md` that shows how to register a `llamacpp` model with a `lora` checkpoint, how to check that the adapter is loaded, and how to make a GGUF adapter. The `lora` checkpoint key has existed since PR 4204; this adds the walk-through. Documentation only.

How the text was checked: Lemonade 2026.49.0 with the `llamacpp` recipe on its CPU backend, on an AMD EPYC CPU. The pull, load and chat-request steps were run with a GGUF adapter, and the request returned parsed `tool_calls`. The Hugging Face checkpoint form is covered by the existing pull documentation. VERIFY-AFTER-BOX: state here whether that form was run for this adapter on a clean cache.

## Section text

## Load a LoRA Adapter

A `llamacpp` model can carry a GGUF LoRA adapter as its `lora` checkpoint. Lemonade downloads the adapter next to the `main` checkpoint and starts llama-server with `--lora <path>`. The base weights stay unchanged, so several tuned models can share one base file.

Tested on Lemonade 2026.49.0 with the `llamacpp` recipe on a CPU backend.

### Requirements

- A base model as a GGUF file.
- A LoRA adapter in GGUF format, trained for that base model. An adapter works only with the architecture and weights it was trained against.
- The `llamacpp` recipe. The `rocmfpx`, `gufo` and `llamacpp-hrx` recipes build their own launch arguments, and these do not include the `lora` checkpoint.

### Make the Adapter

Any tool that writes a llama.cpp LoRA GGUF works. Two examples:

- Train with PEFT, then convert the adapter with llama.cpp's `convert_lora_to_gguf.py`.
- Train with [Ferrotensor](https://github.com/puranikyashaswin/ferrotensor) and export the adapter without merging it into the base:

  ```bash
  ferrotensor finetune --model BASE_DIR --data train.jsonl --out outputs/run
  ferrotensor export-gguf --model BASE_DIR \
      --lora outputs/run/lora_adapters.safetensors --adapter-only --out adapter.gguf
  ```

### Register the Model

Use the `lora` checkpoint type next to `main`:

```bash
lemonade pull user.MyTunedModel \
    --checkpoint main org/base-GGUF:Q4_K_M \
    --checkpoint lora org/adapter-GGUF:adapter.gguf \
    --recipe llamacpp
```

Or describe the model in `user_models.json`:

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

<!-- VERIFY-AFTER-BOX: confirm that this Hugging Face form pulls both files on a clean cache, then delete this comment. -->

A model entry registers one adapter. To add more adapters on top of it, repeat `--lora` in `llamacpp_args`.

### Check That the Adapter Is Loaded

Turn on debug logging, load the model and read the log:

```bash
lemonade config set log_level=debug
lemonade load user.MyTunedModel
lemonade logs
```

Look for `--lora <adapter path>` in the llama-server launch arguments. Then send the same request at temperature 0 to the tuned model and to the base model registered without the `lora` checkpoint. Use a prompt where the adapter should change the reply. Identical replies on one prompt do not show that loading failed, because an adapter can leave a given prompt unchanged.

llama.cpp applies the adapter over whichever quantization of the base you load. An adapter is usually trained against higher-precision weights, so measure quality on your own prompts with the quantization you plan to use.

### Example

[ferrotensor-lemonade](https://github.com/puranikyashaswin/ferrotensor-lemonade) holds an adapter made this way, with its training data and a script that reproduces it.

## Notes for the maintainers

- Local file paths as checkpoints (`--checkpoint lora /path/adapter.gguf`) worked in 2026.49.0 in our runs. They are not in the section because the existing pull documentation shows only repository checkpoints.
- The version line says only what was tested. If you know the first release with `lora` support, add it.
- Source checked in the clone of `main` (5 December 2026): `--lora` is added only in `src/cpp/server/backends/llamacpp/llamacpp_server.cpp` (lines 352 and 515 to 517). The argument builders of `rocmfpx` (`rocmfpx_server.cpp:53`), `llamacpp-hrx` (`hrx_server.cpp:43`) and `gufo` (`gufo_server.cpp:110`) take no `lora` path. The comment at line 513 of `llamacpp_server.cpp` says `llamacpp_args` can stack more adapters. `process_linux.cpp:236-238` logs the launch command line at debug level.
