#!/usr/bin/env bash
# One-command launcher for are-ledger-quickstart.
#
#   ./demo.sh            # the local run: stack up, seed, export, verify, trace, tamper
#   ./demo.sh --local    # same as the default (the README spells it this way)
#   ./demo.sh --offline  # no containers: verify the shipped export, then the offline suite
#   ./demo.sh --down     # stop the stack and delete its data
#
# Every step echoes the command it runs, so the README's numbered steps and this
# script cannot drift apart. If a step fails the script stops with that step's
# exit code — a demo that continues past a failed verification is worse than one
# that stops.
set -euo pipefail

cd "$(dirname "$0")"

MODE="${1:---local}"
START=$(date +%s)
TMPDIR_DEMO=""
LEDGER_PORT=${LEDGER_HTTP_PORT:-18079}
LEDGER_URL=${LEDGER:-http://127.0.0.1:$LEDGER_PORT}

say()  { printf '\n== %s\n' "$*"; }
run()  { printf '\n$ %s\n' "$*"; "$@"; }
elapsed() { printf '%dm %02ds' $(( ($(date +%s) - START) / 60 )) $(( ($(date +%s) - START) % 60 )); }
cleanup() {
  # Ends with an explicit success: a trap whose last command fails turns a
  # clean run into exit 1, which is how a passing demo reports itself broken.
  if [ -n "$TMPDIR_DEMO" ]; then rm -rf "$TMPDIR_DEMO"; fi
  return 0
}
trap cleanup EXIT

case "$MODE" in
  --local|"")
    say "1/6  start the stack"
    ./start.sh

    say "2/6  write the sample decisions"
    run env LEDGER="$LEDGER_URL" ./seed_demo.py

    say "3/6  export a bundle"
    run env LEDGER="$LEDGER_URL" ./ledger_export.py --out evidence.json

    say "4/6  verify it offline"
    run ./ledger_verify.py evidence.json

    say "5/6  trace one incident across systems"
    run env LEDGER="$LEDGER_URL" ./ledger_trace.py

    say "6/6  prove the check bites"
    TMPDIR_DEMO=$(mktemp -d)
    python3 - "$TMPDIR_DEMO" <<'PY'
import json, sys, os
work = sys.argv[1]
bundle = json.load(open("evidence.json", encoding="utf-8"))
edited = json.loads(json.dumps(bundle))
victim = edited["entries"][1]
content = json.loads(victim["content_raw"])
content["note"] = "one byte different"
victim["content_raw"] = json.dumps(content, separators=(",", ":"), sort_keys=True)
json.dump(edited, open(os.path.join(work, "edited.json"), "w", encoding="utf-8"))

truncated = json.loads(json.dumps(bundle))
chain = truncated["entries"][0]["entry_type"]
last = max(e["chain_position"] for e in truncated["entries"] if e["entry_type"] == chain)
truncated["entries"] = [e for e in truncated["entries"]
                        if not (e["entry_type"] == chain and e["chain_position"] == last)]
json.dump(truncated, open(os.path.join(work, "truncated.json"), "w", encoding="utf-8"))
print("  wrote edited.json and truncated.json from evidence.json")
PY

    printf '\n$ ./ledger_verify.py <one edited byte>   (expected: exit 1)\n'
    set +e
    ./ledger_verify.py "$TMPDIR_DEMO/edited.json"
    edited_rc=$?
    printf '\n$ ./ledger_verify.py <newest entry deleted>   (expected: exit 1)\n'
    ./ledger_verify.py "$TMPDIR_DEMO/truncated.json"
    truncated_rc=$?
    set -e
    [ "$edited_rc" -eq 1 ] || { echo "  FAIL: an edited bundle exited $edited_rc, expected 1" >&2; exit 1; }
    [ "$truncated_rc" -eq 1 ] || { echo "  FAIL: a truncated bundle exited $truncated_rc, expected 1" >&2; exit 1; }
    echo "  both tampered bundles were rejected, as they must be"

    say "done in $(elapsed)"
    printf '  evidence   %s/evidence.json\n' "$PWD"
    printf '  gateway    %s\n' "$LEDGER_URL"
    printf '  stop       ./demo.sh --down\n\n'
    ;;

  --offline)
    say "offline  verify the shipped export (no server, no container)"
    run ./ledger_verify.py fixtures/praxis-evidence.json

    say "offline  the suite that bundle backs"
    run python3 -m unittest discover -s tests -v

    say "done in $(elapsed) — nothing was started"
    ;;

  --down)
    say "stop the stack and delete its data"
    if ! compose=$(./compose.sh); then
      echo "  no compose provider found, so there is nothing here to stop with" >&2
      exit 1
    fi
    # shellcheck disable=SC2086  # "docker compose" is two words on purpose
    run $compose down -v
    ;;

  *)
    echo "usage: ./demo.sh [--local|--offline|--down]" >&2
    exit 2
    ;;
esac
