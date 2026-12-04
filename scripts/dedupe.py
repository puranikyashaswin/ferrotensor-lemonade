#!/usr/bin/env python3
"""Overlap between the Hermes training rows and the BFCL v3 test sets.

Checks (1) function names, exact after lower-casing and "." -> "_", and (2) word 8-grams shared between
a BFCL question or function description and a Hermes user turn or tool description. Writes a JSON report
and, with --clean-out, a copy of the train file without the Hermes rows that share a function name or an
8-gram with any BFCL example.

  dedupe.py --train train.jsonl --bfcl ~/data/bfcl --report dedupe.json [--clean-out train.clean.jsonl]
"""
import argparse
import collections
import json
import os
import re

CATS = ["simple", "multiple", "parallel", "parallel_multiple", "irrelevance"]
LIVE = ["live_simple", "live_multiple", "live_parallel", "live_parallel_multiple", "live_irrelevance"]
WORD = re.compile(r"[a-z0-9_]+")


def ngrams(text, n=8):
    w = WORD.findall(text.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def tools_from_system(system):
    m = re.search(r"<tools>\n(.*?)\n</tools>", system, re.S)
    out = []
    for line in (m.group(1).splitlines() if m else []):
        try:
            out.append(json.loads(line)["function"])
        except (ValueError, KeyError):
            pass
    return out


def key(name):
    return name.lower().replace(".", "_")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True); ap.add_argument("--bfcl", required=True)
    ap.add_argument("--report", required=True); ap.add_argument("--clean-out")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--cats", default=",".join(CATS), help="comma list; 'all' = the five v3 sets and the five live sets")
    a = ap.parse_args()
    train = [json.loads(l) for l in open(os.path.expanduser(a.train))]
    h_names = collections.defaultdict(set)   # function key -> train row indexes
    h_grams_user = collections.defaultdict(set)
    h_grams_desc = collections.defaultdict(set)
    for i, r in enumerate(train):
        for f in tools_from_system(r["system"]):
            h_names[key(f["name"])].add(i)
            for g in ngrams(f.get("description", ""), a.n):
                h_grams_desc[g].add(i)
        for g in ngrams(r["prompt"], a.n):
            h_grams_user[g].add(i)
    bad_rows = set()
    report = {"train_rows": len(train), "hermes_function_names": len(h_names), "n": a.n, "by_category": {}}
    cats = CATS + LIVE if a.cats == "all" else a.cats.split(",")
    for cat in cats:
        rows = [json.loads(l) for l in open(f"{os.path.expanduser(a.bfcl)}/BFCL_v3_{cat}.json") if l.strip()]
        name_hit, q_hit, d_hit, any_hit = [], [], [], []
        shared_names = set()
        for r in rows:
            q = " ".join(m["content"] for m in r["question"][0])  # live rows may carry a system turn and earlier turns
            names = {key(f["name"]) for f in r["function"]}
            hit_n = names & set(h_names)
            hit_q = ngrams(q, a.n) & set(h_grams_user)
            hit_d = set()
            for f in r["function"]:
                hit_d |= ngrams(f.get("description", ""), a.n) & set(h_grams_desc)
            if hit_n:
                name_hit.append(r["id"]); shared_names |= hit_n
                for k in hit_n: bad_rows |= h_names[k]
            if hit_q:
                q_hit.append(r["id"])
                for g in hit_q: bad_rows |= h_grams_user[g]
            if hit_d:
                d_hit.append(r["id"])
                for g in hit_d: bad_rows |= h_grams_desc[g]
            if hit_n or hit_q or hit_d:
                any_hit.append(r["id"])
        report["by_category"][cat] = {
            "examples": len(rows), "with_shared_function_name": len(name_hit), "with_shared_question_ngram": len(q_hit),
            "with_shared_description_ngram": len(d_hit), "with_any_overlap": len(any_hit),
            "shared_function_names": sorted(shared_names)[:40], "example_ids_with_overlap": any_hit[:40]}
    report["train_rows_with_any_overlap"] = len(bad_rows)
    report["train_row_indexes_with_overlap"] = sorted(bad_rows)[:200]
    json.dump(report, open(a.report, "w"), indent=1)
    print(json.dumps({k: (v if k != "by_category" else {c: {kk: vv for kk, vv in d.items() if not isinstance(vv, list)}
                                                       for c, d in v.items()}) for k, v in report.items()
                      if k != "train_row_indexes_with_overlap"}, indent=1))
    if a.clean_out:
        with open(a.clean_out, "w") as f:
            for i, r in enumerate(train):
                if i not in bad_rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print("clean rows:", len(train) - len(bad_rows), "->", a.clean_out)


if __name__ == "__main__":
    main()
