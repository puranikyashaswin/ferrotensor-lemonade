#!/usr/bin/env python3
"""30 generic plain-chat prompts (no tools) through an OpenAI-compatible API; saves each reply and the decode speed.

  chat30.py --url http://127.0.0.1:13305/api/v1 --model user.q05base --prompts data/chat30.json --out results/chat30-base.jsonl
"""
import argparse
import json

import requests

ap = argparse.ArgumentParser()
ap.add_argument("--url", required=True); ap.add_argument("--model", default="m")
ap.add_argument("--prompts", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--max-tokens", type=int, default=256)
a = ap.parse_args()
with open(a.out, "w") as f:
    for i, p in enumerate(json.load(open(a.prompts))):
        r = requests.post(f"{a.url}/chat/completions", timeout=600, json={
            "model": a.model, "messages": [{"role": "user", "content": p}],
            "temperature": 0, "max_tokens": a.max_tokens, "seed": 0, "stream": False}).json()
        c = r["choices"][0]
        t = r.get("timings") or {}
        f.write(json.dumps({"i": i, "prompt": p, "reply": c["message"].get("content"), "finish": c.get("finish_reason"),
                            "tool_calls": c["message"].get("tool_calls"), "predicted_n": t.get("predicted_n"),
                            "decode_tok_s": t.get("predicted_per_second")}, ensure_ascii=False) + "\n")
