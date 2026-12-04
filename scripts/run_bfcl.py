#!/usr/bin/env python3
"""Score a model on BFCL v3 through an OpenAI-compatible chat API (llama-server or Lemonade).

One request per example: the user turn and the `tools` list, temperature 0, no
system message (the model's chat template adds its own). Raw replies go to a
JSONL file so the run can resume and be re-scored.

  run_bfcl.py --url http://127.0.0.1:8080/v1 --model NAME --data ~/data/bfcl \
      --cats simple,multiple --out results/base.jsonl [--limit N] [--sample-seed 0] [--workers 2]

  run_bfcl.py --rescore results/base.jsonl --data ~/data/bfcl       # score only
  run_bfcl.py --selftest --data ~/data/bfcl                          # ground truth must score 100%
"""
import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bfcl_lib as B  # noqa: E402

CATS = ["simple", "multiple", "parallel", "parallel_multiple", "irrelevance"]
LIVE_CATS = ["live_simple", "live_multiple", "live_parallel", "live_parallel_multiple", "live_irrelevance"]


def load_cat(data, cat):
    rows = [json.loads(l) for l in open(f"{data}/BFCL_v3_{cat}.json") if l.strip()]
    gt = {}
    p = f"{data}/possible_answer/BFCL_v3_{cat}.json"
    if os.path.exists(p):
        answers = [json.loads(l) for l in open(p) if l.strip()]
        gt = {r["id"]: r["ground_truth"] for r in answers}
        if len(answers) == len(rows):
            # The two files list the rows in the same order. One live row has a different id in each file
            # (live_multiple_1052-79-0 against live_multiple_1052-279-0): pair those by position.
            for row, ans in zip(rows, answers):
                if row["id"] not in gt:
                    assert row["id"].split("-")[0] == ans["id"].split("-")[0], (row["id"], ans["id"])
                    gt[row["id"]] = ans["ground_truth"]
    return rows, gt


def score_record(rec, row, gt):
    """Fill the score fields of one raw record."""
    msg = rec.get("message") or {}
    api_calls, api_ok = B.calls_from_api(msg)
    text_calls = [] if api_calls else B.calls_from_text(msg.get("content") or "")
    calls = api_calls or text_calls
    rec["api_calls"] = len(api_calls)
    rec["text_calls"] = len(text_calls)
    if rec["cat"] in ("irrelevance", "live_irrelevance"):   # live_irrelevance has no answer file: a call is the error
        rec["ast"] = len(calls) == 0
        rec["ast_api"] = len(api_calls) == 0
        rec["api_valid"] = len(api_calls) == 0           # nothing parsed is the right answer here
        rec["reason"] = "" if rec["ast"] else "made_a_call"
        return rec
    docs = row["function"]
    rec["api_valid"] = bool(api_calls) and api_ok
    rec["ast"], rec["reason"] = B.check_answerable(calls, docs, gt[rec["id"]]) if calls else (False, "no_call")
    rec["ast_api"] = bool(api_calls) and api_ok and B.check_answerable(api_calls, docs, gt[rec["id"]])[0]
    return rec


def ask(url, model, row, max_tokens, seed):
    body = {
        "model": model,
        # v3 rows hold one user turn. A few live rows also hold a system turn or earlier turns: send them all, in order.
        "messages": [{"role": m["role"], "content": m["content"]} for m in row["question"][0]],
        "tools": B.to_tools(row["function"]),
        "temperature": 0, "max_tokens": max_tokens, "seed": seed, "stream": False,
    }
    t0 = time.time()
    for attempt in range(3):
        try:
            r = requests.post(f"{url}/chat/completions", json=body, timeout=600)
            r.raise_for_status()
            j = r.json()
            break
        except Exception as e:  # network or server hiccup: retry, then record the error
            err = repr(e)
            time.sleep(2)
    else:
        return {"message": {}, "error": err, "seconds": time.time() - t0}
    out = {"message": j["choices"][0]["message"], "finish": j["choices"][0].get("finish_reason"),
           "usage": j.get("usage"), "seconds": time.time() - t0}
    if "timings" in j:
        t = j["timings"]
        out["timings"] = {k: t.get(k) for k in ("prompt_n", "prompt_per_second", "predicted_n", "predicted_per_second")}
    return out


def summarize(recs):
    by = {}
    for r in recs:
        by.setdefault(r["cat"], []).append(r)
    table = {}
    for cat, rs in by.items():
        n = len(rs)
        table[cat] = {
            "n": n, "ast_correct": sum(r["ast"] for r in rs), "ast_api_only": sum(r["ast_api"] for r in rs),
            "api_valid": sum(r["api_valid"] for r in rs),
            "ast_pct": round(100 * sum(r["ast"] for r in rs) / n, 1),
            "api_valid_pct": round(100 * sum(r["api_valid"] for r in rs) / n, 1),
            "errors": sum(1 for r in rs if r.get("error")),
        }
        dec = [r["timings"]["predicted_per_second"] for r in rs if r.get("timings") and r["timings"].get("predicted_per_second")]
        if dec:
            table[cat]["decode_tok_s_mean"] = round(sum(dec) / len(dec), 1)
    return table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url"); ap.add_argument("--model", default="m")
    ap.add_argument("--data", required=True); ap.add_argument("--cats", default=",".join(CATS))
    ap.add_argument("--out"); ap.add_argument("--limit", type=int, default=0, help="per category; fixed-seed sample")
    ap.add_argument("--sample-seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=2); ap.add_argument("--max-tokens", type=int, default=768)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--rescore"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    data = os.path.expanduser(a.data)

    if a.selftest:
        bad = 0
        for cat in [c for c in a.cats.split(",") if c != "irrelevance"]:
            rows, gt = load_cat(data, cat)
            n_ok = 0
            for row in rows:
                if any(isinstance(o, list) and not o for g in gt[row["id"]] for ps in g.values() for o in ps.values()):
                    print("SELFTEST SKIP (a parameter with an empty allowed list)", row["id"])
                    continue
                calls = [B.gt_to_call(g) for g in gt[row["id"]]]
                ok, why = B.check_answerable(calls, row["function"], gt[row["id"]])
                n_ok += ok
                if not ok and bad < 12:
                    bad += 1
                    print("SELFTEST FAIL", row["id"], why, calls)
            print(f"selftest {cat}: ground truth scores {n_ok}/{len(rows)}")
        return

    cats = a.cats.split(",")
    if a.rescore:
        recs = [json.loads(l) for l in open(a.rescore)]
        cache = {c: load_cat(data, c) for c in cats}
        for r in recs:
            rows, gt = cache[r["cat"]]
            row = next(x for x in rows if x["id"] == r["id"])
            score_record(r, row, gt)
        print(json.dumps(summarize(recs), indent=1))
        with open(a.rescore, "w") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return

    done = {}
    out = os.path.expanduser(a.out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if os.path.exists(out):
        for l in open(out):
            r = json.loads(l)
            done[(r["cat"], r["id"])] = r
    jobs = []
    for cat in cats:
        rows, gt = load_cat(data, cat)
        if a.limit:
            rows = sorted(random.Random(a.sample_seed).sample(rows, min(a.limit, len(rows))), key=lambda r: r["id"])
        for row in rows:
            if (cat, row["id"]) not in done:
                jobs.append((cat, row, gt))
    print(f"{len(done)} done, {len(jobs)} to run", flush=True)

    def work(job):
        cat, row, gt = job
        rec = {"cat": cat, "id": row["id"], **ask(a.url, a.model, row, a.max_tokens, a.seed)}
        return score_record(rec, row, gt)

    t0 = time.time()
    with open(out, "a") as f, ThreadPoolExecutor(a.workers) as ex:
        for i, rec in enumerate(ex.map(work, jobs), 1):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            done[(rec["cat"], rec["id"])] = rec
            if i % 50 == 0:
                print(f"  {i}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
    recs = [r for (c, _), r in done.items() if c in cats]
    print(json.dumps(summarize(recs), indent=1))


if __name__ == "__main__":
    main()
