#!/usr/bin/env python3
"""Render check against a running llama-server (`--jinja`): the training text of a row must equal what the server's
chat template builds from the row's tools and user turn, and the server's chat-completions prompt must have the same
token count. Also counts the tokens of every full training text (system, user, response) against the sequence length.

  tplcheck.py --url http://127.0.0.1:8095 --data data/r1.jsonl [--max-tokens 2048] [--chat-sample 40]
"""
import argparse
import json
import re
import sys

import requests

HEAD, MID, ASSIST = "<|im_start|>system\n", "<|im_end|>\n<|im_start|>user\n", "<|im_end|>\n<|im_start|>assistant\n"


def tools_of(system):
    m = re.search(r"<tools>\n(.*?)\n</tools>", system, re.S)
    return [json.loads(l) for l in m.group(1).splitlines()] if m else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--data", required=True)
    ap.add_argument("--max-tokens", type=int, default=2048); ap.add_argument("--chat-sample", type=int, default=40)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.data)]
    same = diff = 0
    first_diff = None
    lens = []
    chat_same = chat_diff = 0
    for i, r in enumerate(rows):
        tools = tools_of(r["system"])
        expect = HEAD + r["system"] + MID + r["prompt"] + ASSIST
        got = requests.post(a.url + "/apply-template", json={"messages": [{"role": "user", "content": r["prompt"]}], "tools": tools}).json()["prompt"]
        if got == expect:
            same += 1
        else:
            diff += 1
            first_diff = first_diff or {"row": i, "expected_tail": expect[-200:], "got_tail": got[-200:]}
        full = expect + r["response"] + "<|im_end|>\n"
        n = len(requests.post(a.url + "/tokenize", json={"content": full, "add_special": False, "parse_special": True}).json()["tokens"])
        lens.append(n)
        if i < a.chat_sample:
            n_prompt = len(requests.post(a.url + "/tokenize", json={"content": expect, "add_special": False, "parse_special": True}).json()["tokens"])
            u = requests.post(a.url + "/v1/chat/completions", json={"messages": [{"role": "user", "content": r["prompt"]}], "tools": tools,
                                                                 "max_tokens": 1, "temperature": 0}).json()["usage"]["prompt_tokens"]
            chat_same += u == n_prompt; chat_diff += u != n_prompt
    res = {"rows": len(rows), "apply_template_equal_to_training_text": same, "different": diff, "first_difference": first_diff,
           "chat_completions_prompt_tokens_equal": chat_same, "chat_completions_prompt_tokens_different": chat_diff,
           "tokens_max": max(lens), "tokens_mean": round(sum(lens) / len(lens), 1), f"rows_over_{a.max_tokens}": sum(1 for n in lens if n > a.max_tokens),
           "over_indexes": [i for i, n in enumerate(lens) if n > a.max_tokens][:50]}
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
