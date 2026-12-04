#!/usr/bin/env python3
"""Add no-call rows built only from Hermes train rows.

For each chosen row A, keep its user turn and take the `system` turn (with the rendered tools) of a different,
unrelated Hermes row B. The response is a short plain-text answer that names B's tools and says none fits.
The system/prompt format is the one the scorer and Lemonade use (the model's own chat template, rendered by
llama-server /apply-template). No BFCL text is used anywhere.

Unrelated means: no shared tool name, at most MAXSHARE content words shared between A's user turn and B's tool
names and descriptions, and between A's own tool text and B's. Words that occur in more than 5% of rows are ignored.

  make_nocall.py --train data/train.clean.jsonl --out data/train.nocall.jsonl --n 150 --seed 0
"""
import argparse
import collections
import json
import random
import re

WORD = re.compile(r"[a-z]{4,}")
MAXSHARE = 0
MAXCHARS = 5000

TEMPLATES = [
    "None of the tools I have fits this request, so I am not calling any. The available tools are {names}.",
    "I can't do this with the tools I have. They are {names}, and none of them matches what you ask for.",
    "No tool here fits this request. I only have {names}, so I won't call a tool. Tell me if you can share a different one.",
    "I don't have a tool for this. The tools I can use are {names}, and none of them fits, so I'm not making a call.",
    "This request is outside what my tools can do. I have {names}, and none of them applies, so I will not call any.",
    "Sorry, none of the available tools ({names}) fits this request, so I'm not making a tool call.",
]


def tools_of(system):
    m = re.search(r"<tools>\n(.*?)\n</tools>", system, re.S)
    out = []
    for line in (m.group(1).splitlines() if m else []):
        out.append(json.loads(line)["function"])
    return out


def join_names(names):
    q = [f"`{n}`" for n in names]
    if len(q) == 1:
        return q[0]
    return ", ".join(q[:-1]) + " and " + q[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=150); ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.train)]
    info = []
    for r in rows:
        fs = tools_of(r["system"])
        names = [f["name"] for f in fs]
        ttext = " ".join(f["name"].replace("_", " ") + " " + f.get("description", "") for f in fs)
        info.append({"names": set(n.lower() for n in names), "list": names,
                     "tw": set(WORD.findall(ttext.lower())), "pw": set(WORD.findall(r["prompt"].lower()))})
    df = collections.Counter(w for i in info for w in (i["tw"] | i["pw"]))
    common = {w for w, c in df.items() if c > 0.05 * len(rows)}
    for i in info:
        i["tw"] -= common; i["pw"] -= common
    rng = random.Random(a.seed)
    has_call = [k for k, r in enumerate(rows) if "<tool_call>" in r["response"]]
    rng.shuffle(has_call)
    used_b = collections.Counter()
    out, pairs = [], []
    for k in has_call:
        if len(out) >= a.n:
            break
        cands = list(range(len(rows))); rng.shuffle(cands)
        for b in cands:
            if b == k or used_b[b] >= 1:
                continue
            ia, ib = info[k], info[b]
            if ia["names"] & ib["names"]:
                continue
            if len(rows[b]["system"]) + len(rows[k]["prompt"]) > MAXCHARS:
                continue
            if len(ia["pw"] & ib["tw"]) > MAXSHARE or len(ia["tw"] & ib["tw"]) > MAXSHARE:
                continue
            used_b[b] += 1
            names = ib["list"][:4]
            resp = rng.choice(TEMPLATES).format(names=join_names(names))
            out.append({"system": rows[b]["system"], "prompt": rows[k]["prompt"], "response": resp})
            pairs.append((k, b))
            break
    json.dump({"pairs": pairs}, open(a.out + ".pairs.json", "w"))
    with open(a.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"base rows {len(rows)}, no-call rows added {len(out)}, total {len(rows) + len(out)}; common words dropped {len(common)}")


if __name__ == "__main__":
    main()
