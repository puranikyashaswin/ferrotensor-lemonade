#!/usr/bin/env python3
"""The fixed DEV slice that screens every candidate in round 2: 100 rows per BFCL v3 category (all rows when a
category has fewer), a seed-0 sample of the file's rows, ids sorted. This is the same sample run_bfcl.py draws with
`--limit 100 --sample-seed 0`, so the scorer can run the slice directly.

  make_dev_slice.py --data ~/data/bfcl --out data/dev_slice.json
"""
import argparse
import json
import os
import random

CATS = ["simple", "multiple", "parallel", "parallel_multiple", "irrelevance"]

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--per-cat", type=int, default=100); ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args()
out = {"rule": "100 rows per category (all rows if fewer), random.Random(0).sample of the file rows, ids sorted; "
               "eligible = no category more than 3 points below base on the slice; winner = highest mean gain over the "
               "five categories among the eligible; none eligible = smallest worst-category loss",
       "seed": a.seed, "per_category": a.per_cat, "ids": {}}
for cat in CATS:
    rows = [json.loads(l) for l in open(f"{os.path.expanduser(a.data)}/BFCL_v3_{cat}.json") if l.strip()]
    pick = random.Random(a.seed).sample(rows, min(a.per_cat, len(rows)))
    out["ids"][cat] = sorted(r["id"] for r in pick)
    print(cat, len(rows), "->", len(out["ids"][cat]))
json.dump(out, open(a.out, "w"), indent=1)
