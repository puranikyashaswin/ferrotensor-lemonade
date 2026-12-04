#!/usr/bin/env python3
"""R2 = R1 with anchoring: where the base model's own call on a Hermes single-call prompt matches the gold call by
AST, the base model's raw text replaces the gold response.

For each `single` row of R1 the prompt is rendered by llama-server /apply-template (the user turn and the row's tools,
exactly what `--jinja` applies) and completed by /completion at temperature 0, seed 0. The raw text counts when it is
nothing but one `<tool_call>` block, the call parses, and it passes the BFCL AST check (bfcl_lib.check_call: same
function, every gold argument present with the same value after BFCL string normalisation, no extra argument, right
types) against the gold call. A row that fails with its augmented menu gets a second try with the menu of its source
row (without the added distractors); a match there also anchors the row (the call text does not depend on the menu).

  anchor_base.py --url http://127.0.0.1:8095 --r1 data/r1.jsonl --out data/r2.jsonl --pool data/train.clean2.jsonl
"""
import argparse
import collections
import json
import os
import re
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bfcl_lib as B  # noqa: E402

BLOCK = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)


def tools_of(system):
    m = re.search(r"<tools>\n(.*?)\n</tools>", system, re.S)
    return [json.loads(l) for l in m.group(1).splitlines()]


def conv(x):
    if isinstance(x, dict):
        return {k: [conv(v)] for k, v in x.items()}
    if isinstance(x, list):
        return [conv(e) for e in x]
    return x


def raw_completion(url, tools, prompt):
    j = requests.post(url + "/apply-template", json={"messages": [{"role": "user", "content": prompt}], "tools": tools}).json()
    r = requests.post(url + "/completion", json={"prompt": j["prompt"], "temperature": 0, "seed": 0, "n_predict": 1536,
                                                  "cache_prompt": False, "stream": False}, timeout=600).json()
    return r["content"]


def matches(raw, tools, gold):
    """True when raw is one tool_call block whose call passes the AST check against the gold call."""
    # linear check: exactly one block and nothing but whitespace around it (a nested regex backtracks badly on long loops)
    if len(BLOCK.findall(raw)) != 1 or BLOCK.sub("", raw).strip():
        return False, "not_one_block"
    calls = B.calls_from_text(raw)
    if len(calls) != 1:
        return False, "unparsable"
    doc = next((t["function"] for t in tools if t["function"]["name"] == gold["name"]), None)
    if doc is None:
        return False, "no_doc"
    allowed = {gold["name"]: {p: [conv(v)] for p, v in gold["arguments"].items()}}
    ok, why = B.check_call(calls[0], doc, allowed)
    return ok, why or ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--r1", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--pool", required=True)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.r1)]
    meta = json.load(open(a.r1 + ".meta.json"))
    pool = [json.loads(l) for l in open(a.pool)]
    log, stats = [], collections.Counter()
    out, out_meta = [], []
    for row, m in zip(rows, meta):
        row, m = dict(row), dict(m)
        m["anchored"] = False
        if m["kind"] == "single":
            gold = json.loads(BLOCK.findall(row["response"])[0])
            attempts = [("augmented", tools_of(row["system"]))]
            if m.get("distractors"):
                attempts.append(("source_menu", tools_of(pool[m["src"]]["system"])))
            for label, tools in attempts:
                raw = raw_completion(a.url, tools, row["prompt"])
                ok, why = matches(raw, tools, gold)
                log.append({"src": m["src"], "menu": label, "ok": ok, "why": why, "raw": raw})
                if ok:
                    row["response"] = raw.strip()
                    m["anchored"] = True
                    m["anchor_menu"] = label
                    stats["anchored_" + label] += 1
                    break
            stats["single_tried"] += 1
        out.append(row)
        out_meta.append(m)
        stats["rows"] += 1
    with open(a.out, "w") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(out_meta, open(a.out + ".meta.json", "w"))
    with open(a.out + ".anchor-log.jsonl", "w") as f:
        for l in log:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    stats["anchored_total"] = stats["anchored_augmented"] + stats["anchored_source_menu"]
    stats["fail_reasons"] = dict(collections.Counter(l["why"] for l in log if not l["ok"]).most_common(8))
    stats["anchored_text_differs_from_gold"] = sum(1 for r, r1 in zip(out, rows) if r["response"] != r1["response"])
    print(json.dumps(dict(stats), indent=1))
    json.dump(dict(stats), open(a.out + ".stats.json", "w"), indent=1)


if __name__ == "__main__":
    main()
