#!/usr/bin/env bash
# Start the quickstart stack and wait until the gateway answers.
#
# Both application images come from the ledger repository. The ledger image is
# published; the REST gateway image is published by the ledger repo's release
# workflow. If the gateway image for your tag is not available, this script
# builds it from the ledger repository at that tag — that is the "pointed at
# the repo" path, and it needs only git and the container engine.
#
#   ./start.sh                      # ledger 0.3.0, gateway 0.3.1
#   LEDGER_TAG=0.4.0 ./start.sh     # another release
#   GATEWAY_IMAGE=my/gateway:dev ./start.sh   # an image you built yourself
#   LEDGER_SOURCE_DIR=../are-immutable-ledger ./start.sh   # a local checkout
set -euo pipefail

cd "$(dirname "$0")"

# The ledger image is the storage service. 0.3.1 changed only the API layer
# and demo, not src/, so the published 0.3.0 ledger binary is the same build;
# pin 0.3.1 here once that image is published under the same tag.
LEDGER_TAG=${LEDGER_TAG:-0.3.0}
LEDGER_REPO=${LEDGER_REPO:-https://github.com/jkershawrh/are-immutable-ledger.git}
LEDGER_IMAGE=${LEDGER_IMAGE:-ghcr.io/jkershawrh/are-immutable-ledger:$LEDGER_TAG}
# The gateway must return every field the entry hash commits to. Releases
# before 0.3.1 drop idempotency_key from /api/entries, which makes offline
# verification impossible, so the default asks for the first release that
# includes the fix. Override GATEWAY_REF only if you know why.
GATEWAY_REF=${GATEWAY_REF:-0.3.1}
GATEWAY_IMAGE=${GATEWAY_IMAGE:-ghcr.io/jkershawrh/are-ledger-gateway:$GATEWAY_REF}
HTTP_PORT=${LEDGER_HTTP_PORT:-18079}

info() { printf '  %s\n' "$*"; }
die() { printf '  error: %s\n' "$*" >&2; exit 1; }

# ── container engine ────────────────────────────────────────────────
if command -v docker >/dev/null 2>&1; then
    ENGINE=docker
elif command -v podman >/dev/null 2>&1; then
    ENGINE=podman
else
    die "need docker or podman"
fi

# ── compose provider ────────────────────────────────────────────────
if $ENGINE compose version >/dev/null 2>&1; then
    COMPOSE=("$ENGINE" compose)
elif command -v podman-compose >/dev/null 2>&1; then
    COMPOSE=(podman-compose)
elif python3 -c 'import podman_compose' >/dev/null 2>&1; then
    COMPOSE=(python3 -m podman_compose)
else
    die "need a compose provider (docker compose, podman-compose, or python3 -m podman_compose)"
fi

image_present() { $ENGINE image exists "$1" >/dev/null 2>&1; }

# ── resolve the gateway image ───────────────────────────────────────
if image_present "$GATEWAY_IMAGE"; then
    info "gateway image: $GATEWAY_IMAGE (local)"
elif [ -n "${LEDGER_SOURCE_DIR:-}" ]; then
    info "building $GATEWAY_IMAGE from $LEDGER_SOURCE_DIR"
    $ENGINE build --quiet -f "$LEDGER_SOURCE_DIR/api/Dockerfile" -t "$GATEWAY_IMAGE" "$LEDGER_SOURCE_DIR" >/dev/null
    info "built $GATEWAY_IMAGE"
else
    info "pulling $GATEWAY_IMAGE"
    if ! $ENGINE pull --quiet "$GATEWAY_IMAGE" >/dev/null 2>&1; then
        info "not published; looking for release $GATEWAY_REF in the ledger repo"
        ref=""
        for candidate in "v$GATEWAY_REF" "$GATEWAY_REF"; do
            if git ls-remote --exit-code --tags "$LEDGER_REPO" "refs/tags/$candidate" >/dev/null 2>&1; then
                ref=$candidate
                break
            fi
        done
        if [ -z "$ref" ]; then
            for candidate in "$GATEWAY_REF" main; do
                if git ls-remote --exit-code --heads "$LEDGER_REPO" "refs/heads/$candidate" >/dev/null 2>&1; then
                    ref=$candidate
                    info "no v$GATEWAY_REF tag yet; using branch $candidate"
                    break
                fi
            done
        fi
        [ -n "$ref" ] || die "nothing to build from in $LEDGER_REPO (tried $GATEWAY_REF and main)"

        work=$(mktemp -d)
        trap 'rm -rf "$work"' EXIT
        info "cloning $LEDGER_REPO at $ref"
        git clone --quiet --depth 1 --branch "$ref" "$LEDGER_REPO" "$work/ledger"
        $ENGINE build --quiet -f "$work/ledger/api/Dockerfile" -t "$GATEWAY_IMAGE" "$work/ledger" >/dev/null
        info "built $GATEWAY_IMAGE"
    fi
fi

# ── up ──────────────────────────────────────────────────────────────
export LEDGER_IMAGE GATEWAY_IMAGE LEDGER_HTTP_PORT=$HTTP_PORT
info "starting postgres, ledger, gateway"
"${COMPOSE[@]}" up -d

url="http://127.0.0.1:$HTTP_PORT"
for _ in $(seq 1 60); do
    if curl -sf -m 2 "$url/healthz" >/dev/null 2>&1; then
        info "gateway ready at $url"
        printf '\n  export LEDGER=%s\n\n  next: ./seed_demo.py\n\n' "$url"
        exit 0
    fi
    sleep 1
done

die "gateway did not become healthy at $url — check: ${COMPOSE[*]} logs gateway"
