#!/usr/bin/env bash
# One-command reproduce of the Ferrotensor tool-call adapter on stock Lemonade.
#
#   bash scripts/reproduce.sh [ADAPTER]
#
# ADAPTER is a Hugging Face repo id that holds v2-adapter.gguf (default below, a
# placeholder until the adapter is published) or the path of a local adapter GGUF.
#
# On a clean Ubuntu 24.04 x86_64 box (no GPU needed) this script:
#   1. installs the build tools (apt), then Lemonade 2026.49.0 from its pinned release
#      (sha256 checked) and Lemonade's llama.cpp b12633 CPU backend;
#   2. rebuilds the base Qwen2.5-0.5B-Instruct Q4_K_M GGUF as the experiment did
#      (public Hugging Face weights at a pinned revision, Ferrotensor export-gguf at a
#      pinned commit, llama-quantize) and checks it against the frozen sha256.
#      The official Qwen GGUF is not used: its sha256 (74a4da8c...) is not the frozen
#      base (085bf51a...), so the base would not be the file that was scored;
#   3. fetches the adapter GGUF and checks it against the frozen sha256;
#   4. pulls base and base+adapter into Lemonade, sends the fixed prompts of
#      scripts/demo_prompts.json to both, and prints PASS or FAIL for each prompt.
# Exit code 0 only when every prompt passes.
set -euo pipefail

ADAPTER_ARG="${1:-puranikyashaswinsharma/ferrotensor-qwen2.5-0.5b-toolcall-adapter}"
ADAPTER_FILE_NAME="v2-adapter.gguf"

# Pins. Each sha256 is the value recorded in results/FREEZE.md or the digest the host lists.
LEMONADE_VER="2026.49.0"
LEMONADE_URL="https://github.com/lemonade-sdk/lemonade/releases/download/v${LEMONADE_VER}/lemonade-embeddable-${LEMONADE_VER}-ubuntu-x64.tar.gz"
LEMONADE_SHA="3612addafe3e5dcb2dabb477876897cbb4bb27c4d375208333c8dba1859c51e3"
LLAMA_TAG="b12633"   # the build Lemonade 2026.49.0 pins for its CPU backend; checked below
FERRO_REPO="https://github.com/puranikyashaswin/ferrotensor"
FERRO_COMMIT="0a36d9ebe653ca83d9a3e81fe2d5a8fcee773201"
QWEN_REV="7ae557604adf67be50417f59c2c2f167def9a775"
QWEN_ST_SHA="fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"
BASE_SHA="085bf51ae556bc0a113ecf48e3c9d8af43dea21baab7da9b2cce14d0d3f7fdc5"
ADAPTER_SHA="749ef880f532b092e6eb496890c6c44e7d93cffb235b4c0ad0bc48f964ff1cec"
PORT=13305

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROMPTS="${HERE}/demo_prompts.json"
W="${REPRO_HOME:-$HOME/ferrotensor-lemonade-repro}"
mkdir -p "$W"
export PATH="$HOME/.cargo/bin:$W/lemonade:$PATH"

say() { printf '\n== %s\n' "$*"; }
die() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
check_sha() { # file expected label
  local got; got="$(sha256sum "$1" | cut -d' ' -f1)"
  [ "$got" = "$2" ] || die "$3 sha256 is $got, expected $2"
  echo "sha256 ok  $3  ${got}"
}
fetch() { curl -fsSL --retry 3 -o "$2" "$1"; }

[ -f "$PROMPTS" ] || die "scripts/demo_prompts.json not found next to this script"
. /etc/os-release
[ "${ID}" = "ubuntu" ] && [ "${VERSION_ID}" = "24.04" ] && [ "$(uname -m)" = "x86_64" ] \
  || die "needs Ubuntu 24.04 on x86_64 (found ${PRETTY_NAME} $(uname -m))"

say "1/7 build tools (apt)"
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
{ sudo -E apt-get update -qq
  sudo -E apt-get install -y -qq curl ca-certificates jq python3 build-essential pkg-config git libssl-dev rustup; } >"$W/apt.log" 2>&1 \
  || { tail -n 20 "$W/apt.log"; die "apt-get failed"; }
rustup default stable >/dev/null 2>&1
echo "$(lsb_release -ds 2>/dev/null || echo "$PRETTY_NAME"), $(lscpu | sed -n 's/^Model name: *//p'), $(nproc) vCPU"

say "2/7 Lemonade ${LEMONADE_VER} and its llama.cpp ${LLAMA_TAG} CPU backend"
if [ ! -x "$W/lemonade/lemond" ]; then
  fetch "$LEMONADE_URL" "$W/lemonade.tar.gz"
  check_sha "$W/lemonade.tar.gz" "$LEMONADE_SHA" "lemonade-embeddable-${LEMONADE_VER}-ubuntu-x64.tar.gz"
  mkdir -p "$W/lemonade"
  tar -xzf "$W/lemonade.tar.gz" -C "$W/lemonade" --strip-components=0
fi
LEMOND="$(find "$W/lemonade" -type f -name lemond | head -n1)"
LEMONADE="$(find "$W/lemonade" -type f -name lemonade | head -n1)"
[ -n "$LEMOND" ] && [ -n "$LEMONADE" ] || die "lemond or lemonade not found in the tarball"
PATH="$(dirname "$LEMOND"):$PATH"; export PATH
mkdir -p "$W/lem/cache" "$W/lem/conf"
if ! curl -fsS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null 2>&1; then
  nohup "$LEMOND" --host 127.0.0.1 --no-broadcast "$W/lem/cache" "$W/lem/conf" >"$W/lemond.log" 2>&1 &
  for _ in $(seq 1 60); do
    curl -fsS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null 2>&1 && break
    sleep 1
  done
  curl -fsS "http://127.0.0.1:${PORT}/api/v1/health" >/dev/null 2>&1 || die "lemond did not start (see $W/lemond.log)"
fi
lemonade --version
lemonade backends install llamacpp:cpu
LLAMA_QUANT="$(find "$W/lem" -type f -name llama-quantize | head -n1)"
LLAMA_SERVER="$(find "$W/lem" -type f -name llama-server | head -n1)"
[ -n "$LLAMA_QUANT" ] && [ -n "$LLAMA_SERVER" ] || die "llama-quantize or llama-server missing from the Lemonade backend"
"$LLAMA_SERVER" --version 2>&1 | grep -q "build ${LLAMA_TAG#b}" || die "the Lemonade backend is not llama.cpp ${LLAMA_TAG}"

say "3/7 base GGUF: rebuild Qwen2.5-0.5B-Instruct Q4_K_M"
mkdir -p "$W/gguf"
BASE_GGUF="$W/gguf/Qwen2.5-0.5B-Instruct-Q4_K_M.gguf"
if [ ! -f "$BASE_GGUF" ] || [ "$(sha256sum "$BASE_GGUF" | cut -d' ' -f1)" != "$BASE_SHA" ]; then
  # The directory name goes into the GGUF as general.name, so it must be this exact name.
  QWEN="$W/Qwen2.5-0.5B-Instruct"
  mkdir -p "$QWEN"
  for f in config.json generation_config.json merges.txt tokenizer.json tokenizer_config.json vocab.json model.safetensors; do
    fetch "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/${QWEN_REV}/${f}" "$QWEN/${f}"
  done
  check_sha "$QWEN/model.safetensors" "$QWEN_ST_SHA" "Qwen2.5-0.5B-Instruct model.safetensors (rev ${QWEN_REV:0:8})"
  if [ ! -d "$W/ferrotensor/.git" ]; then git clone -q "$FERRO_REPO" "$W/ferrotensor"; fi
  git -C "$W/ferrotensor" checkout -q "$FERRO_COMMIT"
  (cd "$W/ferrotensor" && cargo build --release -p ferrotensor-cli 2>&1 | tail -n 2)
  F16="$W/gguf/Qwen2.5-0.5B-Instruct-f16.gguf"
  rm -f "$F16" "$BASE_GGUF"   # export-gguf refuses an --out that exists
  "$W/ferrotensor/target/release/ferrotensor" export-gguf --model "$QWEN" --out "$F16" --json >"$W/export.json" 2>"$W/export.err" \
    || { cat "$W/export.json" "$W/export.err" | tail -n 5; die "ferrotensor export-gguf failed"; }
  "$LLAMA_QUANT" "$F16" "$BASE_GGUF" Q4_K_M >"$W/quantize.log" 2>&1 || { tail -n 5 "$W/quantize.log"; die "llama-quantize failed"; }
fi
check_sha "$BASE_GGUF" "$BASE_SHA" "base Qwen2.5-0.5B-Instruct-Q4_K_M.gguf (frozen base, rebuilt)"

say "4/7 adapter GGUF"
ADAPTER_GGUF="$W/gguf/${ADAPTER_FILE_NAME}"
if [ -f "$ADAPTER_ARG" ]; then
  cp "$ADAPTER_ARG" "$ADAPTER_GGUF"
else
  case "$ADAPTER_ARG" in TODO*) die "no adapter: pass a local GGUF path or a Hugging Face repo id that holds ${ADAPTER_FILE_NAME}" ;; esac
  fetch "https://huggingface.co/${ADAPTER_ARG}/resolve/main/${ADAPTER_FILE_NAME}" "$ADAPTER_GGUF"
fi
check_sha "$ADAPTER_GGUF" "$ADAPTER_SHA" "adapter ${ADAPTER_FILE_NAME} (round 1 V2, frozen R0)"

say "5/7 pull base and base+adapter into Lemonade"
# A local GGUF must be given by its absolute path; a bare file name is read as a Hugging Face repo.
for m in user.repro-base user.repro-lora; do lemonade delete "$m" >/dev/null 2>&1 || true; done
printf '$ lemonade pull user.repro-base \\\n    --checkpoint main %s \\\n    --recipe llamacpp\n' "$BASE_GGUF"
lemonade pull user.repro-base --checkpoint main "$BASE_GGUF" --recipe llamacpp
printf '$ lemonade pull user.repro-lora \\\n    --checkpoint main %s \\\n    --checkpoint lora %s \\\n    --recipe llamacpp\n' "$BASE_GGUF" "$ADAPTER_GGUF"
lemonade pull user.repro-lora --checkpoint main "$BASE_GGUF" --checkpoint lora "$ADAPTER_GGUF" --recipe llamacpp

say "6/7 fixed prompts (BFCL v3 non-live DEV rows), temperature 0, seed 0"
RESULT=0
PROMPTS="$PROMPTS" PORT="$PORT" python3 -I - <<'PY' | tee "$W/prompt-results.txt" || RESULT=$?
import json, os, subprocess, sys, textwrap, urllib.request

P = json.load(open(os.environ["PROMPTS"]))
URL = f"http://127.0.0.1:{os.environ['PORT']}/api/v1/chat/completions"
LABEL = {"user.repro-base": "base", "user.repro-lora": "adapter"}


def ask(model, row):
    body = {"model": model, "messages": row["messages"], "tools": row["tools"], "stream": False, **P["request"]}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    msg = json.load(urllib.request.urlopen(req, timeout=300))["choices"][0]["message"]
    calls = [(c["function"]["name"], json.loads(c["function"]["arguments"] or "{}")) for c in msg.get("tool_calls") or []]
    return calls, (msg.get("content") or "").strip()


def show(calls, text):
    if calls:
        return "TOOL CALL  " + "; ".join(f"{n}({json.dumps(a)})" for n, a in calls)
    return "PLAIN TEXT " + textwrap.shorten(text, 76, placeholder=" ...")


def ok(want, calls):
    if want["tool_call"] is None:
        return not calls
    return len(calls) == 1 and calls[0][0] == want["tool_call"] and calls[0][1] == want.get("arguments", calls[0][1])


got = {}
for model in ("user.repro-base", "user.repro-lora"):
    subprocess.run(["lemonade", "load", model], check=True, stdout=subprocess.DEVNULL)
    print(f"\n-- {LABEL[model]}: {model}", flush=True)
    for i, row in enumerate(P["prompts"], 1):
        calls, text = ask(model, row)
        got[(model, row["id"])] = (calls, text)
        print(f"   Q{i} {row['messages'][-1]['content']}", flush=True)
        print(f"      tools: {', '.join(t['function']['name'] for t in row['tools'])}", flush=True)
        print(f"      {LABEL[model]:7s} -> {show(calls, text)}", flush=True)

print("\n== 7/7 result")
fails = 0
for i, row in enumerate(P["prompts"], 1):
    b = got[("user.repro-base", row["id"])][0]
    a = got[("user.repro-lora", row["id"])][0]
    good = ok(row["expect"]["base"], b) and ok(row["expect"]["adapter"], a)
    fails += not good
    print(f"{'PASS' if good else 'FAIL'}  Q{i} {row['kind']} ({row['id']}): {row['check']}")
sys.exit(1 if fails else 0)
PY

say "versions and hashes"
echo "lemonade      $(lemonade --version 2>&1 | head -n1)"
echo "llama.cpp     ${LLAMA_TAG} CPU ($("$LLAMA_SERVER" --version 2>&1 | grep -m1 version || true))"
echo "ferrotensor   ${FERRO_COMMIT:0:12} (builds the base GGUF only)"
echo "base GGUF     $(sha256sum "$BASE_GGUF" | cut -d' ' -f1)  $(basename "$BASE_GGUF") ($(stat -c%s "$BASE_GGUF") bytes)"
echo "adapter GGUF  $(sha256sum "$ADAPTER_GGUF" | cut -d' ' -f1)  $(basename "$ADAPTER_GGUF") ($(stat -c%s "$ADAPTER_GGUF") bytes)"
if [ "$RESULT" -eq 0 ]; then printf '\nALL PASS (2 of 2 prompts)\n'; else printf '\nFAIL: at least one prompt did not match\n'; fi
exit "$RESULT"
