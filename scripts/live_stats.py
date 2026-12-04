#!/usr/bin/env python3
"""Final live test table: base vs winner adapter (primary) and winner merged (second row) on the five BFCL v3 live
sets. 95% Wilson intervals, paired flips against the base, exact McNemar p (two-sided binomial on the discordant
pairs). A set with fewer than 50 rows is marked "directional".

  live_stats.py --a results/live-a-base.jsonl --b results/live-b-adapter.jsonl [--c results/live-c-merged.jsonl] \
      --winner R1 --json results/live.json --md results/live.md [--exclude ids.json]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from final_stats import load, mcnemar_exact, wilson  # noqa: E402

CATS = ["live_simple", "live_multiple", "live_parallel", "live_parallel_multiple", "live_irrelevance"]
ROWS = {"a": "base Q4_K_M", "b": "base Q4_K_M + adapter (stock Lemonade LoRA path)", "c": "merged Q4_K_M"}


def flips(data, cat, ids, x, y):
    w2r = sum(1 for i in ids if not data[x][(cat, i)]["ast"] and data[y][(cat, i)]["ast"])
    r2w = sum(1 for i in ids if data[x][(cat, i)]["ast"] and not data[y][(cat, i)]["ast"])
    return {"wrong_to_right": w2r, "right_to_wrong": r2w, "mcnemar_exact_p": mcnemar_exact(w2r, r2w)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True); ap.add_argument("--b", required=True); ap.add_argument("--c")
    ap.add_argument("--winner", required=True)
    ap.add_argument("--json", required=True); ap.add_argument("--md", required=True)
    ap.add_argument("--extra", default="")
    ap.add_argument("--exclude", help="JSON {set: [ids]}: rows to leave out in a second table (training rows overlapped them)")
    a = ap.parse_args()
    keys = "abc" if a.c else "ab"
    data = {k: load(getattr(a, k)) for k in keys}
    out = {"winner": a.winner, "rows": {k: ROWS[k] for k in keys}, "cats": {}}
    for cat in CATS:
        ids = sorted(i for (c, i) in data["a"] if c == cat)
        for k in keys:
            assert all((cat, i) in data[k] for i in ids) and len(ids) > 0, (cat, k)
        e = {"n": len(ids), "directional": len(ids) < 50}
        for k in keys:
            rs = [data[k][(cat, i)] for i in ids]
            ast = sum(bool(r["ast"]) for r in rs)
            api = sum(bool(r["api_valid"]) for r in rs)
            lo, hi = wilson(ast, len(ids))
            e[k] = {"ast": ast, "ast_pct": round(100 * ast / len(ids), 1), "ast_ci": [round(lo, 1), round(hi, 1)],
                    "api_valid": api, "api_pct": round(100 * api / len(ids), 1),
                    "errors": sum(1 for r in rs if r.get("error"))}
        e["b_vs_a"] = flips(data, cat, ids, "a", "b")
        if a.c:
            e["c_vs_a"] = flips(data, cat, ids, "a", "c")
            e["c_vs_b"] = flips(data, cat, ids, "b", "c")
        out["cats"][cat] = e
    json.dump(out, open(a.json, "w"), indent=1)
    L = [f"# BFCL v3 live sets (final test, scored once), winner {a.winner}", "",
         "Qwen2.5-0.5B-Instruct Q4_K_M through Lemonade 2026.49.0 on AMD EPYC (CPU), temperature 0, seed 0, one request at a time. "
         "AST % (95% Wilson CI). Sets with fewer than 50 rows are directional only.", "",
         "| set | n | base | adapter | merged |" if a.c else "| set | n | base | adapter |",
         "|---|---|---|---|---|" if a.c else "|---|---|---|---|"]
    for cat in CATS:
        e = out["cats"][cat]
        name = cat + (" (directional)" if e["directional"] else "")
        cells = [f"{e[k]['ast_pct']} ({e[k]['ast_ci'][0]}-{e[k]['ast_ci'][1]}), {e[k]['ast']}/{e['n']}" for k in keys]
        L.append(f"| {name} | {e['n']} | " + " | ".join(cells) + " |")
    L += ["", "Paired flips against base (wrong to right / right to wrong) and exact McNemar p:", "",
          "| set | adapter vs base | p | merged vs base | p |" if a.c else "| set | adapter vs base | p |",
          "|---|---|---|---|---|" if a.c else "|---|---|---|"]
    for cat in CATS:
        e = out["cats"][cat]
        cells = [f"+{e['b_vs_a']['wrong_to_right']} / -{e['b_vs_a']['right_to_wrong']}", f"{e['b_vs_a']['mcnemar_exact_p']:.3g}"]
        if a.c:
            cells += [f"+{e['c_vs_a']['wrong_to_right']} / -{e['c_vs_a']['right_to_wrong']}", f"{e['c_vs_a']['mcnemar_exact_p']:.3g}"]
        L.append(f"| {cat} | " + " | ".join(cells) + " |")
    if a.exclude:
        ex = json.load(open(a.exclude))
        out["excluding_overlap"] = {}
        L += ["", "Sensitivity: the same table without the live rows that share a function name or an 8-gram with a training row "
              "(listed in " + os.path.basename(a.exclude) + "):", "",
              "| set | n | base | adapter | adapter vs base | p |", "|---|---|---|---|---|---|"]
        for cat in CATS:
            ids = [i for i in sorted(i for (c, i) in data["a"] if c == cat) if i not in set(ex.get(cat, []))]
            lo = {k: sum(bool(data[k][(cat, i)]["ast"]) for i in ids) for k in "ab"}
            f = flips(data, cat, ids, "a", "b")
            out["excluding_overlap"][cat] = {"n": len(ids), "base": lo["a"], "adapter": lo["b"], **f}
            L.append(f"| {cat} | {len(ids)} | {100 * lo['a'] / len(ids):.1f} | {100 * lo['b'] / len(ids):.1f} | "
                     f"+{f['wrong_to_right']} / -{f['right_to_wrong']} | {f['mcnemar_exact_p']:.3g} |")
        json.dump(out, open(a.json, "w"), indent=1)
    if a.extra:
        L += ["", a.extra]
    open(a.md, "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
