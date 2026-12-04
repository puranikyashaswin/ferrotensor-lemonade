#!/usr/bin/env python3
"""NousResearch/hermes-function-calling-v1 (func-calling-singleturn) to Ferrotensor SFT jsonl.

Each row is {"system", "prompt", "response"}:
  system   = what the model's own chat template puts in the system turn when the row's tools are passed
             (rendered by llama-server /apply-template, so training sees exactly what Lemonade serves)
  prompt   = the user turn
  response = the tool calls as <tool_call>{"name": ..., "arguments": {...}}</tool_call> blocks, one per
             call, or the plain-text answer for rows with no call.
The 1,088 shortest rows (Qwen2.5 token count of the whole ChatML text, ties by id) are kept, shuffled
with a fixed seed, and split 1,033 train / 55 val.

  prep_hermes.py --data ~/data/hermes --model ~/models/Qwen2.5-0.5B-Instruct --server http://127.0.0.1:8095 --out ~/data/sft
"""
import argparse
import ast
import collections
import json
import os
import random
import re

import requests
from transformers import AutoTokenizer

BLOCK = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)
SYS_HEAD, SYS_TAIL = "<|im_start|>system\n", "<|im_end|>\n<|im_start|>user\n"
USER_TAIL = "<|im_end|>\n<|im_start|>assistant\n"


def parse_calls(text):
    calls = []
    for block in BLOCK.findall(text):
        try:
            obj = json.loads(block)
        except ValueError:
            try:
                obj = ast.literal_eval(block)  # older rows use Python-style dicts
            except (ValueError, SyntaxError):
                return None
        if not isinstance(obj, dict) or "name" not in obj or not isinstance(obj.get("arguments", {}), (dict, str)):
            return None
        args = obj.get("arguments", {})
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                return None
        calls.append({"name": obj["name"], "arguments": args})
    return calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--model", required=True)
    ap.add_argument("--server", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--keep", type=int, default=1088); ap.add_argument("--val", type=int, default=55)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    tok = AutoTokenizer.from_pretrained(os.path.expanduser(a.model))
    rows = json.load(open(os.path.expanduser(a.data) + "/func-calling-singleturn.json"))
    stats = collections.Counter()
    out = []
    for r in rows:
        conv = r["conversations"]
        user, asst = conv[1]["value"], conv[2]["value"]
        tools = json.loads(r["tools"]) if isinstance(r["tools"], str) else r["tools"]
        n_blocks = len(BLOCK.findall(asst))
        calls = parse_calls(asst)
        if calls is None:
            stats["dropped_unparsable_call"] += 1
            continue
        if n_blocks:
            response = "\n".join("<tool_call>\n" + json.dumps(c, ensure_ascii=False) + "\n</tool_call>" for c in calls)
        else:
            response = asst.strip()
        resp = requests.post(a.server + "/apply-template", json={
            "messages": [{"role": "user", "content": user}], "tools": tools}).json()
        if "prompt" not in resp:
            stats["dropped_template_error"] += 1
            print("template error", r["id"], str(resp)[:200])
            continue
        rend = resp["prompt"]
        assert rend.startswith(SYS_HEAD) and rend.endswith(USER_TAIL), rend[:80]
        body = rend[len(SYS_HEAD):-len(USER_TAIL)]
        system, _, user_back = body.partition(SYS_TAIL)
        assert user_back == user, "template changed the user turn"
        text = rend + response + "<|im_end|>\n"
        out.append({"id": r["id"], "n_calls": len(calls), "tokens": len(tok(text)["input_ids"]),
                    "category": r["category"], "row": {"system": system, "prompt": user, "response": response}})
    stats["rows_converted"] = len(out)
    stats["rows_no_call"] = sum(1 for o in out if o["n_calls"] == 0)
    stats["rows_parallel_ge2"] = sum(1 for o in out if o["n_calls"] >= 2)
    out.sort(key=lambda o: (o["tokens"], o["id"]))
    kept = out[:a.keep]
    stats["kept"] = len(kept)
    stats["kept_max_tokens"] = kept[-1]["tokens"]
    stats["kept_no_call"] = sum(1 for o in kept if o["n_calls"] == 0)
    stats["kept_single_call"] = sum(1 for o in kept if o["n_calls"] == 1)
    stats["kept_parallel_ge2"] = sum(1 for o in kept if o["n_calls"] >= 2)
    random.Random(a.seed).shuffle(kept)
    val, train = kept[:a.val], kept[a.val:]
    os.makedirs(os.path.expanduser(a.out), exist_ok=True)
    for name, part in (("train", train), ("val", val)):
        with open(os.path.expanduser(a.out) + f"/{name}.jsonl", "w") as f:
            for o in part:
                f.write(json.dumps(o["row"], ensure_ascii=False) + "\n")
    with open(os.path.expanduser(a.out) + "/ids.json", "w") as f:
        json.dump({"train": [o["id"] for o in train], "val": [o["id"] for o in val]}, f)
    stats["train"], stats["val"] = len(train), len(val)
    stats["train_calls_hist"] = dict(sorted(collections.Counter(o["n_calls"] for o in train).items()))
    stats["val_calls_hist"] = dict(sorted(collections.Counter(o["n_calls"] for o in val).items()))
    json.dump(dict(stats), open(os.path.expanduser(a.out) + "/stats.json", "w"), indent=1)
    print(json.dumps(dict(stats), indent=1))


if __name__ == "__main__":
    main()
