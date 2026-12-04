#!/usr/bin/env python3
"""Final table: per category and row, AST and api_valid counts with 95% Wilson CIs, paired flips against the
base row (wrong->right, right->wrong), exact McNemar p (two-sided binomial test on the discordant pairs).

  final_stats.py --a results/final-a-base.jsonl --b results/final-b-adapter.jsonl --c results/final-c-merged.jsonl \
      --json results/final.json --md results/final.md [--decode a=..,b=..,c=..]
"""
import argparse
import json
import math

CATS = ["simple", "multiple", "parallel", "parallel_multiple", "irrelevance"]
ROWS = {"a": "base Q4_K_M", "b": "base Q4_K_M + adapter (Lemonade LoRA path)", "c": "merged Q4_K_M"}


def wilson(k, n, z=1.959964):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def load(path):
    return {(r["cat"], r["id"]): r for r in map(json.loads, open(path))}


def main():
    ap = argparse.ArgumentParser()
    for k in "abc":
        ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--json", required=True); ap.add_argument("--md", required=True)
    ap.add_argument("--extra", default="", help="free text lines appended to the markdown")
    a = ap.parse_args()
    data = {k: load(getattr(a, k)) for k in "abc"}
    out = {"rows": ROWS, "cats": {}}
    for cat in CATS:
        ids = sorted(i for (c, i) in data["a"] if c == cat)
        for k in "bc":
            assert all((cat, i) in data[k] for i in ids), (cat, k)
        entry = {"n": len(ids)}
        for k in "abc":
            rs = [data[k][(cat, i)] for i in ids]
            ast = sum(bool(r["ast"]) for r in rs)
            api = sum(bool(r["api_valid"]) for r in rs)
            lo, hi = wilson(ast, len(ids))
            alo, ahi = wilson(api, len(ids))
            dec = [r["timings"]["predicted_per_second"] for r in rs if r.get("timings") and r["timings"].get("predicted_per_second")]
            entry[k] = {"ast": ast, "ast_pct": round(100 * ast / len(ids), 1), "ast_ci": [round(lo, 1), round(hi, 1)],
                        "api_valid": api, "api_pct": round(100 * api / len(ids), 1), "api_ci": [round(alo, 1), round(ahi, 1)],
                        "errors": sum(1 for r in rs if r.get("error")),
                        "decode_tok_s": round(sum(dec) / len(dec), 1) if dec else None}
        for k in "bc":
            w2r = sum(1 for i in ids if not data["a"][(cat, i)]["ast"] and data[k][(cat, i)]["ast"])
            r2w = sum(1 for i in ids if data["a"][(cat, i)]["ast"] and not data[k][(cat, i)]["ast"])
            entry[f"{k}_vs_a"] = {"wrong_to_right": w2r, "right_to_wrong": r2w, "mcnemar_exact_p": mcnemar_exact(w2r, r2w)}
        w2r = sum(1 for i in ids if not data["b"][(cat, i)]["ast"] and data["c"][(cat, i)]["ast"])
        r2w = sum(1 for i in ids if data["b"][(cat, i)]["ast"] and not data["c"][(cat, i)]["ast"])
        entry["c_vs_b"] = {"wrong_to_right": w2r, "right_to_wrong": r2w, "mcnemar_exact_p": mcnemar_exact(w2r, r2w)}
        out["cats"][cat] = entry
    json.dump(out, open(a.json, "w"), indent=1)
    L = ["# Final BFCL v3 scores, Qwen2.5-0.5B-Instruct, Lemonade 2026.49.0 on AMD EPYC (CPU), temperature 0, full sets", "",
         "AST % (95% Wilson CI) | api_valid %", "",
         "| category | n | (a) base Q4_K_M | (b) base + adapter | (c) merged Q4_K_M |", "|---|---|---|---|---|"]
    for cat in CATS:
        e = out["cats"][cat]
        cells = [f"{e[k]['ast_pct']} ({e[k]['ast_ci'][0]}-{e[k]['ast_ci'][1]}) | {e[k]['api_pct']}" for k in "abc"]
        L.append(f"| {cat} | {e['n']} | " + " | ".join(c.replace(" | ", " / ") for c in cells) + " |")
    L += ["", "Paired flips against (a): wrong->right / right->wrong, exact McNemar p", "",
          "| category | b vs a | p | c vs a | p | c vs b | p |", "|---|---|---|---|---|---|---|"]
    for cat in CATS:
        e = out["cats"][cat]
        row = [cat]
        for key in ("b_vs_a", "c_vs_a", "c_vs_b"):
            f = e[key]
            row += [f"+{f['wrong_to_right']} / -{f['right_to_wrong']}", f"{f['mcnemar_exact_p']:.3g}"]
        L.append("| " + " | ".join(row) + " |")
    L += ["", "Decode speed, tok/s (mean of per-request llama-server rate, all categories pooled by category mean):", ""]
    for k in "abc":
        v = [out["cats"][c][k]["decode_tok_s"] for c in CATS if out["cats"][c][k]["decode_tok_s"]]
        L.append(f"- ({k}) {ROWS[k]}: {round(sum(v) / len(v), 1) if v else 'n/a'}")
    if a.extra:
        L += ["", a.extra]
    open(a.md, "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
