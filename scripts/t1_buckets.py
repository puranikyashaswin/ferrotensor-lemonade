#!/usr/bin/env python3
"""Failure buckets for scored BFCL records (round 1 outputs).

Each failed answerable row falls in exactly one bucket, checked in this order:
  no_call        no call was parsed
  same_repeated  two or more calls, all to one function, where the ground truth names two or more different functions
  too_few        fewer calls than the ground truth
  too_many       more calls than the ground truth
  wrong_function same number of calls, but the multiset of function names differs from the ground truth
  wrong_args     same function names, the AST check still fails
Irrelevance rows are not bucketed (a call there is the failure).

  t1_buckets.py --data DIR --rows base=a.jsonl,adapter=b.jsonl,merged=c.jsonl --cats simple,parallel_multiple --json out.json --md out.md
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bfcl_lib as B  # noqa: E402

ORDER = ["no_call", "same_repeated", "too_few", "too_many", "wrong_function", "wrong_args"]


def key(name):
    return name.replace(".", "_")


def calls_of(rec):
    msg = rec.get("message") or {}
    api, _ = B.calls_from_api(msg)
    return api or B.calls_from_text(msg.get("content") or "")


def bucket(rec, gt):
    calls = calls_of(rec)
    gnames = [key(next(iter(g))) for g in gt]
    if not calls:
        return "no_call"
    cnames = [key(c["name"]) if isinstance(c.get("name"), str) else "?" for c in calls]
    if len(calls) >= 2 and len(set(cnames)) == 1 and len(set(gnames)) >= 2:
        return "same_repeated"
    if len(calls) < len(gt):
        return "too_few"
    if len(calls) > len(gt):
        return "too_many"
    if sorted(cnames) != sorted(gnames):
        return "wrong_function"
    return "wrong_args"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--rows", required=True)
    ap.add_argument("--cats", required=True); ap.add_argument("--json", required=True); ap.add_argument("--md", required=True)
    a = ap.parse_args()
    cats = a.cats.split(",")
    named = [x.split("=", 1) for x in a.rows.split(",")]
    recs = {n: {(r["cat"], r["id"]): r for r in map(json.loads, open(p))} for n, p in named}
    out, md = {}, []
    for cat in cats:
        gt = {}
        for l in open(f"{a.data}/possible_answer/BFCL_v3_{cat}.json"):
            if l.strip():
                r = json.loads(l); gt[r["id"]] = r["ground_truth"]
        ids = sorted(i for (c, i) in recs[named[0][0]] if c == cat)
        out[cat] = {}
        md += [f"### {cat} (n={len(ids)})", "", "| bucket | " + " | ".join(n for n, _ in named) + " |", "|---|" + "---|" * len(named)]
        counts = {}
        for n, _ in named:
            c = collections.Counter(bucket(recs[n][(cat, i)], gt[i]) for i in ids if not recs[n][(cat, i)]["ast"])
            counts[n] = c
            out[cat][n] = {"correct": sum(1 for i in ids if recs[n][(cat, i)]["ast"]), **{b: c.get(b, 0) for b in ORDER}}
        for b in ORDER:
            md.append(f"| {b} | " + " | ".join(str(counts[n].get(b, 0)) for n, _ in named) + " |")
        md.append("| correct | " + " | ".join(str(out[cat][n]["correct"]) for n, _ in named) + " |")
        # rows the base got right and another row got wrong: where do the regressions fall
        base = named[0][0]
        for n, _ in named[1:]:
            reg = collections.Counter(bucket(recs[n][(cat, i)], gt[i]) for i in ids
                                      if recs[base][(cat, i)]["ast"] and not recs[n][(cat, i)]["ast"])
            gain = sum(1 for i in ids if not recs[base][(cat, i)]["ast"] and recs[n][(cat, i)]["ast"])
            out[cat][n]["regressions_vs_base"] = {b: reg.get(b, 0) for b in ORDER}
            out[cat][n]["gains_vs_base"] = gain
            md += ["", f"{n}: {gain} rows fixed against {base}; {sum(reg.values())} rows broken: " +
                   ", ".join(f"{b} {reg.get(b, 0)}" for b in ORDER)]
        md.append("")
    json.dump(out, open(a.json, "w"), indent=1)
    open(a.md, "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
