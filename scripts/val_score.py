#!/usr/bin/env python3
"""Tool-call accuracy on the Hermes val rows through an OpenAI-compatible API (llama-server or Lemonade).

Each val row is {system, prompt, response}. The tools are read back from the rendered system turn, sent as the
`tools` list with the user turn (temperature 0, no system message, as run_bfcl.py does), so the model's own chat
template renders the same text it was trained on. Scores, per row:
  exact  = the parsed calls (API `tool_calls`, `<tool_call>` text as fallback) equal the expected calls as a multiset
           of (name, arguments), after JSON canonicalisation; for a row with no expected call: no call was made
  names  = the multiset of function names equals the expected one
  api    = the API returned valid parsed tool_calls (or none, for the no-call row)

  val_score.py --url http://127.0.0.1:8080/v1 --val data/val.jsonl --out results/val-v1.jsonl
"""
import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bfcl_lib as B  # noqa: E402

BLOCK = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)


def tools_of(system):
    m = re.search(r"<tools>\n(.*?)\n</tools>", system, re.S)
    return [json.loads(l) for l in (m.group(1).splitlines() if m else [])]


def canon(call):
    return json.dumps({"n": call["name"], "a": call["arguments"]}, sort_keys=True, ensure_ascii=False)


def expected(resp):
    return [json.loads(b) for b in BLOCK.findall(resp)]


def one(url, model, row):
    body = {"model": model, "messages": [{"role": "user", "content": row["prompt"]}], "tools": tools_of(row["system"]),
            "temperature": 0, "max_tokens": 1536, "seed": 0, "stream": False}
    r = requests.post(f"{url}/chat/completions", json=body, timeout=600)
    r.raise_for_status()
    msg = r.json()["choices"][0]["message"]
    api, ok = B.calls_from_api(msg)
    calls = api or B.calls_from_text(msg.get("content") or "")
    exp = expected(row["response"])
    if exp:
        exact = sorted(canon(c) for c in calls) == sorted(canon(c) for c in exp)
        names = sorted(c["name"] for c in calls) == sorted(c["name"] for c in exp)
        api_ok = bool(api) and ok
    else:
        exact = names = api_ok = len(calls) == 0
    return {"expected_calls": len(exp), "got_calls": len(calls), "exact": exact, "names": names, "api": api_ok,
            "content": msg.get("content")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--val", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--model", default="m")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.val)]
    with ThreadPoolExecutor(a.workers) as ex:
        res = list(ex.map(lambda r: one(a.url, a.model, r), rows))
    with open(a.out, "w") as f:
        for i, r in enumerate(res):
            f.write(json.dumps({"i": i, **r}, ensure_ascii=False) + "\n")
    n = len(res)
    s = {k: sum(r[k] for r in res) for k in ("exact", "names", "api")}
    print(json.dumps({"n": n, **s, "exact_pct": round(100 * s["exact"] / n, 1), "names_pct": round(100 * s["names"] / n, 1)}))


if __name__ == "__main__":
    main()
