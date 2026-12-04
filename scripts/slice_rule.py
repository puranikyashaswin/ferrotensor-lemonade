#!/usr/bin/env python3
"""Round 2 selection rule on the fixed DEV slice (data/dev_slice.json), applied exactly as written before any R1 to R3 score.

  slice_rule.py --slice data/dev_slice.json --base results/s3/final-a-base.jsonl --cand R0=results/s3/final-b-adapter.jsonl R1=... --json out.json --md out.md

Each JSONL may hold more rows than the slice (the full DEV run of round 1); only the slice ids are scored.
Eligible: no category more than 3.0 points below the base on the slice.
Among the eligible: the highest mean gain over the five categories (candidate minus base, in points).
None eligible: the smallest worst-category loss; the trade-off is reported.
"""
import argparse
import json

CATS = ["simple", "multiple", "parallel", "parallel_multiple", "irrelevance"]


def load(path, ids):
    out = {c: {} for c in CATS}
    for l in open(path):
        r = json.loads(l)
        if r["cat"] in out and r["id"] in ids[r["cat"]]:
            out[r["cat"]][r["id"]] = bool(r["ast"])
    return out


def pct(d):
    return {c: 100.0 * sum(d[c].values()) / len(d[c]) for c in CATS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slice", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--cand", nargs="+", required=True, help="NAME=path")
    ap.add_argument("--json", required=True); ap.add_argument("--md", required=True)
    a = ap.parse_args()
    ids = {c: set(v) for c, v in json.load(open(a.slice))["ids"].items()}
    base = load(a.base, ids)
    for c in CATS:
        assert len(base[c]) == len(ids[c]), (c, len(base[c]), len(ids[c]))
    bp = pct(base)
    res = {"n": {c: len(ids[c]) for c in CATS}, "base": bp, "cands": {}}
    for item in a.cand:
        name, path = item.split("=", 1)
        d = load(path, ids)
        for c in CATS:
            assert len(d[c]) == len(ids[c]), (name, c, len(d[c]), len(ids[c]))
        p = pct(d)
        gain = {c: p[c] - bp[c] for c in CATS}
        res["cands"][name] = {"pct": p, "gain": gain, "mean_gain": sum(gain.values()) / 5,
                              "worst_loss": -min(0.0, min(gain.values())),
                              "eligible": all(gain[c] >= -3.0 for c in CATS)}
    elig = [n for n, v in res["cands"].items() if v["eligible"]]
    if elig:
        win = max(elig, key=lambda n: res["cands"][n]["mean_gain"])
        why = "eligible (no category more than 3 points below base); highest mean gain over the five categories"
    else:
        win = min(res["cands"], key=lambda n: res["cands"][n]["worst_loss"])
        why = "none eligible; smallest worst-category loss (trade-off reported)"
    res["eligible"] = elig; res["winner"] = win; res["reason"] = why
    json.dump(res, open(a.json, "w"), indent=1)
    names = list(res["cands"])
    md = ["| category (n) | base | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for c in CATS:
        md.append(f"| {c} ({res['n'][c]}) | {bp[c]:.1f} | " + " | ".join(
            f"{res['cands'][n]['pct'][c]:.1f} ({res['cands'][n]['gain'][c]:+.1f})" for n in names) + " |")
    md.append("| mean gain | | " + " | ".join(f"{res['cands'][n]['mean_gain']:+.2f}" for n in names) + " |")
    md.append("| worst loss | | " + " | ".join(f"{res['cands'][n]['worst_loss']:.1f}" for n in names) + " |")
    md.append("| eligible | | " + " | ".join("yes" if res["cands"][n]["eligible"] else "no" for n in names) + " |")
    md.append(f"\nWinner: {win}. Rule applied: {why}.")
    open(a.md, "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
