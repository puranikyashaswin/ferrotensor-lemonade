#!/usr/bin/env python3
"""Round 2 training set R1, built only from the Hermes train rows (data/train.clean2.jsonl; no BFCL text).

Row kinds in the output (also in OUT.meta.json, one entry per row, same order):
  single    a Hermes single-call row; about two thirds get 2 to 4 distractor tools in a shuffled menu
  multi     a Hermes multi-call row (2 or more calls), cut to --multi rows, keeping the most calls first
  cross     two single-call rows joined: both requests in one user turn, the union of both menus in shuffled
            order (at least one unused tool), both gold calls in order. Rejected: a tool name in both menus,
            near-duplicate requests, called functions with similar names, a row used more than twice, a pair
            twice, a text longer than the longest Hermes training row.
  nocall_far    user turn of one row, tools of an unrelated row (as in round 1), a plain-text answer
  nocall_near   as above, but the tools come from the same domain (1 to 3 shared content words) with no shared
                tool-name word, so only the function differs
  text      the Hermes rows that have no call and a plain-text answer (as in round 1)
The system turn is rendered exactly as llama-server renders the Qwen2.5 tools block (checked byte for byte
against all 1,212 stored rows).

  make_round2.py --train data/train.clean2.jsonl --out data/r1.jsonl --seed 0
"""
import argparse
import collections
import json
import random
import re

HEAD = ("You are Qwen, created by Alibaba Cloud. You are a helpful assistant.\n\n# Tools\n\nYou may call one or more "
        "functions to assist with the user query.\n\nYou are provided with function signatures within <tools></tools> "
        "XML tags:\n<tools>")
TAIL = ("\n</tools>\n\nFor each function call, return a json object with function name and arguments within "
        "<tool_call></tool_call> XML tags:\n<tool_call>\n{\"name\": <function-name>, \"arguments\": <args-json-object>}"
        "\n</tool_call>")
BLOCK = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)
WORD = re.compile(r"[a-z]{4,}")
CONNECTORS = ["Also,", "Separately,", "In addition,", "On another matter,"]
TEMPLATES = [
    "None of the tools I have fits this request, so I am not calling any. The available tools are {names}.",
    "I can't do this with the tools I have. They are {names}, and none of them matches what you ask for.",
    "No tool here fits this request. I only have {names}, so I won't call a tool. Tell me if you can share a different one.",
    "I don't have a tool for this. The tools I can use are {names}, and none of them fits, so I'm not making a call.",
    "This request is outside what my tools can do. I have {names}, and none of them applies, so I will not call any.",
    "Sorry, none of the available tools ({names}) fits this request, so I'm not making a tool call.",
]


def render(tools):
    return HEAD + "".join("\n" + json.dumps(t, ensure_ascii=False) for t in tools) + TAIL


def tools_of(system):
    m = re.search(r"<tools>\n(.*?)\n</tools>", system, re.S)
    return [json.loads(l) for l in m.group(1).splitlines()]


def norm(name):
    return name.lower().replace(".", "_")


def toks(name):
    return {t for t in re.split(r"[_.\s]+", name.lower()) if t}


def words(text):
    return set(WORD.findall(text.lower()))


def tool_text(t):
    f = t["function"]
    return f["name"].replace("_", " ") + " " + f.get("description", "")


def join_names(names):
    q = [f"`{n}`" for n in names]
    return q[0] if len(q) == 1 else ", ".join(q[:-1]) + " and " + q[-1]


def size(row):
    return len(row["system"]) + len(row["prompt"]) + len(row["response"])


def call_text(calls):
    return "\n".join("<tool_call>\n" + json.dumps(c, ensure_ascii=False) + "\n</tool_call>" for c in calls)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cross", type=int, default=300); ap.add_argument("--multi", type=int, default=250)
    ap.add_argument("--nocall-far", type=int, default=75); ap.add_argument("--nocall-near", type=int, default=75)
    ap.add_argument("--distract-share", type=float, default=2 / 3)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    rows = [json.loads(l) for l in open(a.train)]
    cap = max(size(r) for r in rows)
    info = []
    for i, r in enumerate(rows):
        tools = tools_of(r["system"])
        assert render(tools) == r["system"], i
        calls = [json.loads(b) for b in BLOCK.findall(r["response"])]
        info.append({"i": i, "tools": tools, "calls": calls, "names": [t["function"]["name"] for t in tools]})
    stats = collections.Counter()

    # Words in more than 5 percent of rows carry no domain signal.
    df = collections.Counter()
    for r, inf in zip(rows, info):
        inf["pw"] = words(r["prompt"])
        inf["tw"] = set().union(*(words(tool_text(t)) for t in inf["tools"]))
        df.update(inf["pw"] | inf["tw"])
    common = {w for w, c in df.items() if c > 0.05 * len(rows)}
    for inf in info:
        inf["pw"] -= common; inf["tw"] -= common

    # Distractor pool: every distinct tool (first definition per name).
    pool = {}
    for inf in info:
        for t in inf["tools"]:
            pool.setdefault(norm(t["function"]["name"]), t)
    pool_list = sorted(pool.values(), key=lambda t: norm(t["function"]["name"]))
    pool_words = {norm(t["function"]["name"]): words(tool_text(t)) - common for t in pool_list}

    def pick_distractors(menu_tools, called, prompt_words, k):
        have = {norm(t["function"]["name"]) for t in menu_tools}
        called_toks = [toks(n) for n in called]

        def ok(t):
            n = norm(t["function"]["name"])
            if n in have:
                return False
            tk = toks(t["function"]["name"])
            return all(len(tk & c) / max(1, len(tk | c)) < 0.5 for c in called_toks)
        out = []
        for _ in range(k):
            if rng.random() < 0.5:   # same domain: best word overlap with the request, picked among the top 15
                scored = sorted((t for t in pool_list if ok(t)),
                                key=lambda t: (-len(prompt_words & pool_words[norm(t["function"]["name"])]),
                                               norm(t["function"]["name"])))[:15]
                cand = rng.choice(scored) if scored else None
            else:
                cand = None
                for _try in range(50):
                    t = rng.choice(pool_list)
                    if ok(t):
                        cand = t; break
            if cand is None:
                break
            out.append(cand); have.add(norm(cand["function"]["name"]))
        return out

    singles = [inf for inf in info if len(inf["calls"]) == 1]
    multis = [inf for inf in info if len(inf["calls"]) >= 2]
    texts = [inf for inf in info if not inf["calls"]]
    stats.update(pool_rows=len(rows), pool_single=len(singles), pool_multi=len(multis), pool_text=len(texts), size_cap_chars=cap)

    out, meta = [], []

    def emit(kind, system, prompt, response, **kw):
        out.append({"system": system, "prompt": prompt, "response": response})
        meta.append({"kind": kind, **kw})

    # single: distractors on about two thirds
    order = list(range(len(singles))); rng.shuffle(order)
    with_d = set(order[:round(a.distract_share * len(singles))])
    for n, inf in enumerate(singles):
        r = rows[inf["i"]]
        tools, added = list(inf["tools"]), []
        if n in with_d:
            for k in (rng.randint(2, 4), 3, 2, 1):   # fewer distractors when the row would get too long
                added = pick_distractors(tools, [c["name"] for c in inf["calls"]], inf["pw"], k)
                tools2 = tools + added
                rng.shuffle(tools2)
                if len(render(tools2)) + len(r["prompt"]) + len(r["response"]) <= cap:
                    tools = tools2
                    break
                added = []
        emit("single", render(tools), r["prompt"], r["response"], src=inf["i"], distractors=[t["function"]["name"] for t in added])
        stats["single_with_distractors"] += bool(added)

    # multi: the cut keeps the rows with the most calls first (all rows with 4 or more calls, then 3, then 2), random
    # inside a call count. Round 1's parallel_multiple failures are rows with 3 or 4 gold calls where the adapter
    # stopped at 1 or 2 (T1), and the cross rows below already supply the 2-call examples.
    rng.shuffle(multis)
    keep = sorted(multis, key=lambda inf: -len(inf["calls"]))[:a.multi]
    rng.shuffle(keep)
    for inf in keep[:a.multi]:
        r = rows[inf["i"]]
        emit("multi", r["system"], r["prompt"], r["response"], src=inf["i"], n_calls=len(inf["calls"]))
    # text rows
    for inf in texts:
        r = rows[inf["i"]]
        emit("text", r["system"], r["prompt"], r["response"], src=inf["i"])

    # cross: pairs of single-call rows
    used = collections.Counter(); seen = set(); n_cross = 0; tries = 0
    idx = [inf["i"] for inf in singles]
    while n_cross < a.cross and tries < 200000:
        tries += 1
        ia, ib = rng.sample(idx, 2)
        if used[ia] >= 2 or used[ib] >= 2 or (min(ia, ib), max(ia, ib)) in seen:
            continue
        A, B = info[ia], info[ib]
        na = {norm(n) for n in A["names"]}; nb = {norm(n) for n in B["names"]}
        if na & nb:
            continue                                     # a tool name in both menus
        ca, cb = A["calls"][0]["name"], B["calls"][0]["name"]
        if len(toks(ca) & toks(cb)) / max(1, len(toks(ca) | toks(cb))) >= 0.5:
            continue                                     # called functions too alike
        if len(A["pw"] & B["pw"]) / max(1, len(A["pw"] | B["pw"])) > 0.2 or len(A["tw"] & B["tw"]) / max(1, len(A["tw"] | B["tw"])) > 0.3:
            continue                                     # near-duplicate requests or tools
        tools = A["tools"] + B["tools"]
        added = []
        if len(tools) < 3:
            added = pick_distractors(tools, [ca, cb], A["pw"] | B["pw"], rng.randint(1, 2))
            tools = tools + added
        rng.shuffle(tools)
        prompt = rows[ia]["prompt"] + "\n\n" + rng.choice(CONNECTORS) + " " + rows[ib]["prompt"]
        response = call_text(A["calls"] + B["calls"])
        system = render(tools)
        if len(system) + len(prompt) + len(response) > cap:
            continue
        seen.add((min(ia, ib), max(ia, ib))); used[ia] += 1; used[ib] += 1; n_cross += 1
        emit("cross", system, prompt, response, src=[ia, ib], menu=len(tools), distractors=[t["function"]["name"] for t in tools
             if norm(t["function"]["name"]) not in {norm(ca), norm(cb)}])
    stats["cross"] = n_cross

    # no-call rows: far (round 1 rule) and near-miss
    call_rows = [inf for inf in info if inf["calls"]]
    used_b = set(); n_far = n_near = 0
    for kind, want in (("nocall_far", a.nocall_far), ("nocall_near", a.nocall_near)):
        order_a = list(call_rows); rng.shuffle(order_a)
        got = 0
        for A in order_a:
            if got >= want:
                break
            cands = [b for b in info if b["i"] != A["i"] and b["i"] not in used_b and len(b["tools"]) <= 4]
            rng.shuffle(cands)
            for B in cands:
                if {norm(n) for n in A["names"]} & {norm(n) for n in B["names"]}:
                    continue
                if len(rows[B["i"]]["system"]) + len(rows[A["i"]]["prompt"]) > 5000:
                    continue
                shared_p = len(A["pw"] & B["tw"]); shared_t = len(A["tw"] & B["tw"])
                name_tokens_a = set().union(*(toks(n) for n in A["names"])); name_tokens_b = set().union(*(toks(n) for n in B["names"]))
                if kind == "nocall_far":
                    if shared_p > 0 or shared_t > 0:
                        continue
                else:
                    if not (1 <= shared_p <= 3) or shared_t < 1 or (name_tokens_a & name_tokens_b):
                        continue
                used_b.add(B["i"]); got += 1
                resp = rng.choice(TEMPLATES).format(names=join_names(B["names"][:4]))
                emit(kind, rows[B["i"]]["system"], rows[A["i"]]["prompt"], resp, src=[A["i"], B["i"]], shared_prompt_words=shared_p)
                break
        stats[kind] = got

    # shuffle all rows once (seeded) so epochs mix the kinds
    perm = list(range(len(out))); rng.shuffle(perm)
    out = [out[i] for i in perm]; meta = [meta[i] for i in perm]
    with open(a.out, "w") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(meta, open(a.out + ".meta.json", "w"))
    stats["rows"] = len(out)
    stats["rows_with_call"] = sum(1 for m in meta if not m["kind"].startswith("nocall") and m["kind"] != "text")
    stats["max_chars"] = max(size(r) for r in out)
    stats["kinds"] = dict(collections.Counter(m["kind"] for m in meta))
    calls_hist = collections.Counter(len(BLOCK.findall(r["response"])) for r in out)
    stats["calls_hist"] = dict(sorted(calls_hist.items()))
    menu_hist = collections.Counter(len(tools_of(r["system"])) for r in out)
    stats["menu_hist"] = dict(sorted(menu_hist.items()))
    print(json.dumps(dict(stats), indent=1))
    json.dump(dict(stats), open(a.out + ".stats.json", "w"), indent=1)


if __name__ == "__main__":
    main()
