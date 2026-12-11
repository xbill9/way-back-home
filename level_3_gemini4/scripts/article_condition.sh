#!/bin/bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

# One billed measurement for the Gemini 4 Live article: start the backend with
# the given environment, run scripts/scan_accuracy.py against it, stop it, and
# keep the server log and the Live wire trace beside the scan results.
#
#   scripts/article_condition.sh <label> [--rounds N] [--scan "<flags>"] -- [ENV=value ...]
#   scripts/article_condition.sh stock --adk 2.16.0 -- PYTHONPATH=<a 2.16.0 build>
#   scripts/article_condition.sh delay-1.0 --scan "--stimulus-delay 1.0" --
#
# Output: $OUT_DIR/<label>.{txt,json,server.log,wire.jsonl}
# (OUT_DIR defaults to docs/article-gemini4/evidence).
#
# Every run is checked against docs/article-gemini4/versions.lock, before the
# server starts and again after the scan, using what the server's own
# environment imports. Any difference refuses the run or fails it, because the
# interpreter is shared: on 2026-12-10 another project's `pip install -r` put
# websockets back under ADK's <16 cap in the middle of a re-run, and twenty
# runs went out on the wrong version with nothing to show it but the stamp.
# `--adk 2.16.0` expects that ADK instead (a PYTHONPATH build of it).

LABEL="$1"
shift
ROUNDS=2
EXPECT_ADK=""
if [ "${1:-}" = "--adk" ]; then
    EXPECT_ADK="$2"
    shift 2
fi
if [ "${1:-}" = "--rounds" ]; then
    ROUNDS="$2"
    shift 2
fi
SCAN_ARGS=""
if [ "${1:-}" = "--scan" ]; then
    SCAN_ARGS="$2"
    shift 2
fi
[ "${1:-}" = "--" ] && shift

OUT_DIR="${OUT_DIR:-docs/article-gemini4/evidence}"
mkdir -p "$OUT_DIR"
OUT="$OUT_DIR/$LABEL"
rm -f "$OUT".wire.jsonl "$OUT".server.log

LOCK=$(realpath "${VERSIONS_LOCK:-docs/article-gemini4/versions.lock}")
check_versions() {  # when; prints mismatches, returns non-zero on any
    (cd backend && env "$@" python3 - "$LOCK" "$EXPECT_ADK" <<'PY'
import importlib.metadata as m, sys, google.adk, google.genai
want = dict(l.strip().split("==") for l in open(sys.argv[1]) if "==" in l)
if sys.argv[2]:
    want["google-adk"] = sys.argv[2]
have = {p: m.version(p) for p in want}
have["google-adk"] = google.adk.__version__
have["google-genai"] = google.genai.__version__
bad = [f"{p}: want {v}, have {have[p]}" for p, v in want.items() if have[p] != v]
print("\n".join(bad))
sys.exit(1 if bad else 0)
PY
    )
}
if ! MISMATCH=$(check_versions "$@"); then
    echo "refusing $LABEL: versions differ from $LOCK" >&2
    echo "$MISMATCH" >&2
    exit 2
fi

# A server already on 8080 would answer in place of ours, with its own
# environment and its own trace file, and the run would look fine.
if curl -sf -o /dev/null http://127.0.0.1:8080/api/config; then
    echo "port 8080 is already serving; stop that server first" >&2
    exit 1
fi

KEY=$(<"$HOME/gemini.key")
(
    cd backend
    exec env GOOGLE_API_KEY="$KEY" GEMINI_API_KEY="$KEY" GEMINI_KEY="$KEY" \
        GOOGLE_GENAI_USE_VERTEXAI=False WIRE_TRACE="$PWD/../$OUT.wire.jsonl" \
        "$@" python3 app/main.py
) >"$OUT.server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null || true; wait $SERVER 2>/dev/null || true' EXIT

for _ in $(seq 1 40); do
    curl -sf -o /dev/null http://127.0.0.1:8080/api/config && break
    sleep 0.5
done

{
    echo "# $(date -Is) label=$LABEL rounds=$ROUNDS scan: ${SCAN_ARGS:-defaults} env: $*"
    # What the server imports, in the server's own environment -- not what pip
    # lists, which misses a PYTHONPATH override such as an ADK main checkout.
    (cd backend && env "$@" python3 -c '
import importlib.metadata as m, os, google.adk, google.genai
print(f"# google-adk=={google.adk.__version__} imported from {os.path.dirname(google.adk.__file__)}")
print(f"# google-genai=={google.genai.__version__}")
for p in ("fastapi", "uvicorn", "websockets"):
    print(f"# {p}=={m.version(p)}")
')
    # shellcheck disable=SC2086  # SCAN_ARGS is a flag list, split on purpose
    python3 scripts/scan_accuracy.py --rounds "$ROUNDS" $SCAN_ARGS --json "$OUT.json" 2>&1 || true
} >"$OUT.txt"
if ! MISMATCH=$(check_versions "$@"); then
    {
        echo "# VERSION CHANGED DURING THIS RUN; discard it"
        echo "$MISMATCH" | sed 's/^/# /'
    } >>"$OUT.txt"
    echo "FAILED $LABEL: versions changed during the run" >&2
    echo "$MISMATCH" >&2
    exit 3
fi
tail -3 "$OUT.txt" | head -1
