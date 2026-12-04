"""BFCL v3 helpers: tool conversion, tool-call parsing and the AST checker.

The checker follows the rules of the Berkeley Function-Calling Leaderboard
(ast_checker.py): function name match; every required argument present; no
argument the function does not define; every argument has the declared type;
every value is one of the allowed values in the possible-answer file (strings
compared after the BFCL normalisation); an argument whose allowed list lacks ""
must be given. Parallel categories match calls to ground-truth calls one to one
in any order. The irrelevance category is correct when no call is made.
"""
import json
import re

TYPE_MAP = {
    "dict": "object", "object": "object", "float": "number", "number": "number",
    "integer": "integer", "int": "integer", "string": "string", "str": "string",
    "boolean": "boolean", "bool": "boolean", "array": "array", "list": "array",
    "tuple": "array", "any": "string",
}
PY_TYPE = {
    "integer": int, "float": float, "number": float, "string": str, "boolean": bool,
    "array": list, "tuple": list, "list": list, "dict": dict, "object": dict,
}


def convert_schema(node):
    """Rewrite a BFCL parameter schema into JSON Schema types (as BFCL's own OpenAI handler does)."""
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if key == "type" and isinstance(value, str):
                out[key] = TYPE_MAP.get(value, value)
            else:
                out[key] = convert_schema(value)
        return out
    if isinstance(node, list):
        return [convert_schema(v) for v in node]
    return node


def to_tools(function_docs):
    """BFCL function docs to an OpenAI `tools` list. Function names keep their dots."""
    return [
        {"type": "function", "function": {
            "name": f["name"], "description": f.get("description", ""),
            "parameters": convert_schema(f["parameters"])}}
        for f in function_docs
    ]


# ---------------------------------------------------------------- tool-call parsing

TOOL_CALL_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)


def calls_from_api(message):
    """(calls, ok): calls from the API's parsed `tool_calls`; ok is False when one has bad JSON arguments."""
    calls, ok = [], True
    for tc in message.get("tool_calls") or []:
        fn = tc.get("function") or {}
        name, args = fn.get("name"), fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                ok = False
                args = None
        if not isinstance(name, str) or not isinstance(args, dict):
            ok = False
        calls.append({"name": name, "arguments": args})
    return calls, ok


def calls_from_text(text):
    """Fallback: <tool_call> blocks (or one bare JSON call or list) in the message text."""
    calls = []
    blocks = TOOL_CALL_RE.findall(text or "")
    if not blocks and text:
        # An unclosed block, or a bare JSON object or array.
        m = re.search(r"<tool_call>\s*(.*)$", text, re.S)
        blocks = [m.group(1)] if m else [text.strip()]
    for block in blocks:
        try:
            obj = json.loads(block)
        except ValueError:
            continue
        for item in obj if isinstance(obj, list) else [obj]:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                args = item.get("arguments", item.get("parameters", {}))
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        continue
                if isinstance(args, dict):
                    calls.append({"name": item["name"], "arguments": args})
    return calls


# ---------------------------------------------------------------- AST checker

_STD = re.compile(r"[ ,./\-_*^]")


def std_str(s):
    return _STD.sub("", s).lower().replace("'", '"')


def norm(x):
    if isinstance(x, str):
        return std_str(x)
    if isinstance(x, (list, tuple)):
        return [norm(v) for v in x]
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    return x


def _value_matches(value, allowed_entry):
    """One value against one allowed entry. A dict entry maps key -> list of allowed values."""
    if isinstance(allowed_entry, dict) and isinstance(value, dict):
        for k, v in value.items():
            if k not in allowed_entry:
                return False
            opts = allowed_entry[k]
            if not any(_value_matches(v, o) for o in (opts if isinstance(opts, list) else [opts])):
                return False
        for k, opts in allowed_entry.items():
            if k not in value and not (isinstance(opts, list) and "" in opts):
                return False
        return True
    if isinstance(allowed_entry, list) and isinstance(value, list) and len(allowed_entry) == len(value) \
            and any(isinstance(a, (dict, list)) for a in allowed_entry):
        return all(_value_matches(v, a) for v, a in zip(value, allowed_entry))
    return norm(value) == norm(allowed_entry)


def _type_ok(value, declared, spec):
    py = PY_TYPE.get(declared)
    if declared == "any":
        return True
    if py is None:
        return True
    if declared in ("float", "number") and type(value) is int:
        return True
    if type(value) is not py:
        return False
    if py is list and isinstance(spec.get("items"), dict) and spec["items"].get("type"):
        item_decl = spec["items"]["type"]
        for v in value:
            if not _type_ok(v, item_decl, spec["items"]):
                return False
    return True


def check_call(call, doc, allowed):
    """(ok, reason): one model call against its function doc and one possible-answer entry {name: {param: [allowed...]}}."""
    (gt_name, gt_params), = allowed.items()
    # BFCL compares the model's name with the function doc's name (the possible-answer key can differ
    # from it in a few rows, e.g. simple_363).
    if call["name"].replace(".", "_") != doc["name"].replace(".", "_"):
        return False, "wrong_name"
    props = doc["parameters"].get("properties", {})
    required = doc["parameters"].get("required", [])
    args = call["arguments"]
    for r in required:
        if r not in args:
            return False, f"missing_required:{r}"
    for p, v in args.items():
        if p not in props or p not in gt_params:
            return False, f"unexpected_param:{p}"
        if not _type_ok(v, props[p].get("type", "any"), props[p]):
            return False, f"type:{p}"
        opts = gt_params[p]
        if not any(_value_matches(v, o) for o in opts):
            return False, f"value:{p}"
    for p, opts in gt_params.items():
        if p not in args and "" not in opts:
            return False, f"missing_optional_value:{p}"
    return True, ""


def check_answerable(calls, docs, ground_truth):
    """BFCL simple, multiple, parallel, parallel_multiple. ground_truth is a list of {name: {param: [allowed]}}."""
    if len(calls) != len(ground_truth):
        return False, f"call_count:{len(calls)}!={len(ground_truth)}"
    by_name = {d["name"].replace(".", "_"): d for d in docs}
    used, reasons = set(), []
    for gt in ground_truth:
        gt_name = next(iter(gt)).replace(".", "_")
        doc = by_name.get(gt_name) or (docs[0] if len(docs) == 1 else None)
        if doc is None:
            return False, "no_doc_for_ground_truth"
        hit = False
        for i, call in enumerate(calls):
            if i in used or not isinstance(call.get("arguments"), dict) or not isinstance(call.get("name"), str):
                continue
            ok, why = check_call(call, doc, gt)
            if ok:
                used.add(i)
                hit = True
                break
            reasons.append(why)
        if not hit:
            return False, (reasons[-1] if reasons else "no_call")
    return True, ""


def _concrete(x):
    if isinstance(x, dict):
        out = {}
        for k, opts in x.items():
            if isinstance(opts, list):
                pick = next((o for o in opts if o != ""), None)
                if pick is None:
                    continue
                out[k] = _concrete(pick)
            else:
                out[k] = _concrete(opts)
        return out
    if isinstance(x, list):
        return [_concrete(v) for v in x]
    return x


def gt_to_call(gt_entry):
    """A call that satisfies a ground-truth entry (for the scorer self-test)."""
    (name, params), = gt_entry.items()
    args = {}
    for p, opts in params.items():
        if "" in opts:  # optional: leave it out
            continue
        args[p] = _concrete(opts[0])
    return {"name": name, "arguments": args}
