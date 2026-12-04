# live_multiple: what the 119 losses and 76 gains are

From the stored outputs in results/live/ (no model run). Every row has one gold call. A row is a loss when the base is right and the adapter is wrong (right to wrong), a gain when the base is wrong and the adapter is right (wrong to right). The totals match results/live.md: +76 / -119 for the adapter, +79 / -105 for the merged model.

## Adapter against base

Losses are bucketed by what the adapter output was. Gains are bucketed by what the base output was. Buckets are the ones of scripts/t1_buckets.py: no call (no call was parsed), wrong function (one call, to a function that is not the gold one), wrong arguments (the gold function, the AST check fails), too few or too many calls.

| bucket | right to wrong (adapter output) | wrong to right (base output) |
|---|---|---|
| no call | 14 | 8 |
| wrong function | 49 | 14 |
| wrong arguments | 55 | 52 |
| too few calls | 0 | 0 |
| too many calls | 1 | 2 |
| total | 119 | 76 |

Reading, stated plainly:
- 14 of the 119 losses (12%) are rows where the adapter made no call. 105 of 119 (88%) are rows where it still made a call: 49 to the wrong function, 55 with wrong arguments, 1 with two calls.
- The base has 23 no-call rows on live_multiple and the adapter has 38. That is 15 more, against a net loss of 43 correct rows. Calling less explains a small part of the live_multiple cost. Most of it is a worse choice of function or arguments.
- The gains are mostly argument fixes (52 of 76). 8 of the 76 are rows where the base made no call and the adapter made the right one.

## Merged model against base (second row, for comparison)

| bucket | right to wrong (merged output) | wrong to right (base output) |
|---|---|---|
| no call | 7 | 11 |
| wrong function | 38 | 15 |
| wrong arguments | 58 | 50 |
| too few calls | 0 | 0 |
| too many calls | 2 | 3 |
| total | 105 | 79 |

## Rows with no call, all five live sets

Parsed with the same function as the buckets above (calls from the API field, else from text). On the four answerable sets a row with no call is wrong. On live_irrelevance it is right.

| set | n | base | adapter | merged |
|---|---|---|---|---|
| live_simple | 258 | 8 | 39 | 30 |
| live_multiple | 1053 | 23 | 38 | 20 |
| live_parallel | 16 | 0 | 3 | 1 |
| live_parallel_multiple | 24 | 0 | 2 | 2 |
| live_irrelevance | 882 | 515 | 640 | 586 |

The adapter makes fewer calls on every set, and that is the trained behaviour. On live_simple it is the larger part of the change (31 more no-call rows) while the net flips are +13 / -18. The live_irrelevance counts equal the correct counts in results/live.md (515, 640, 586).

## How this was made

Rows of results/live/live-a-base.jsonl, live-b-adapter.jsonl and live-c-merged.jsonl with `cat` equal to `live_multiple` (1,053 each), joined by id to the gold calls of BFCL v3 `possible_answer/BFCL_v3_live_multiple.json` (dataset revision 61fc0608cfd831fcfbbaa676ebdfef0ed963eeda; the one id that differs between the two files, live_multiple_1052-79-0 and live_multiple_1052-279-0, is paired by position as in scripts/run_bfcl.py). The correct counts of the re-read rows are 436, 393 and 410, equal to results/live.md. Files used: question file sha256 af2520ac5bb0b05aa9b8abe14a79b87198e5a3137a707d4f5633c792330f0cee, answer file sha256 97e90d59c5bd76c55a2920ce93e5566e9046307d3f558578f085f9d3a56c3084.

```python
import json, sys, collections
sys.path.insert(0, "scripts")
import t1_buckets as T
D = sys.argv[1]            # BFCL v3 data dir with possible_answer/
cat = "live_multiple"
q = [json.loads(l)["id"] for l in open(f"{D}/BFCL_v3_{cat}.json") if l.strip()]
g = [json.loads(l) for l in open(f"{D}/possible_answer/BFCL_v3_{cat}.json") if l.strip()]
gt = {r["id"]: r["ground_truth"] for r in g}
pos = {a: b["id"] for a, b in zip(q, g)}
def load(p):
    return {r["id"]: r for r in map(json.loads, open("results/live/" + p)) if r["cat"] == cat}
b, a = load("live-a-base.jsonl"), load("live-b-adapter.jsonl")
bk = lambda rec, i: T.bucket(rec, gt[pos.get(i, i)])
lost = collections.Counter(bk(a[i], i) for i in b if b[i]["ast"] and not a[i]["ast"])
gained = collections.Counter(bk(b[i], i) for i in b if not b[i]["ast"] and a[i]["ast"])
print(lost, gained)
```
