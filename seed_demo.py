#!/usr/bin/env python3
"""Write a small, clearly-labelled sample of agent decisions into the ledger.

The real quickstart goal is reading evidence, not producing it, so this script
exists only to give the reader something to read: six entries across three
sources, four of which share one correlation id so `ledger_trace.py` has a
cross-system story to tell. The records are synthetic and say so in their
content — they are not captured agent traffic.

Re-running is safe: every entry carries an idempotency key, so the ledger
returns the original entry instead of appending a duplicate (HTTP 409).

Exit codes: 0 all entries written or already present, 1 a write failed.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

from _common import default_endpoint, default_token, fetch_json

INVESTIGATION = "inc-2026-1209-7f3a"

ENTRIES = [
    {
        "entry_type": "agent.decision",
        "source_id": "praxis-gateway",
        "correlation_id": INVESTIGATION,
        "agent_id": "hr-copilot/bob",
        "idempotency_key": "seed-01",
        "content": {
            "note": "synthetic sample written by seed_demo.py",
            "action": "Allowed",
            "tool": "hr.read_compensation",
            "actor": "bob",
            "roles": ["hr"],
            "policy_line": "allow if role.hr",
        },
    },
    {
        "entry_type": "agent.decision",
        "source_id": "praxis-gateway",
        "correlation_id": INVESTIGATION,
        "agent_id": "hr-copilot/eve",
        "idempotency_key": "seed-02",
        "content": {
            "note": "synthetic sample written by seed_demo.py",
            "action": "Denied",
            "tool": "hr.read_ssn",
            "actor": "eve",
            "roles": ["hr"],
            "policy_line": "require(perm.view_ssn)",
            "status_code": "403 permission_denied",
        },
    },
    {
        "entry_type": "db.access",
        "source_id": "postgres-audit",
        "correlation_id": INVESTIGATION,
        "agent_id": "hr-mcp-server",
        "idempotency_key": "seed-03",
        "content": {
            "note": "synthetic sample written by seed_demo.py",
            "action": "Read",
            "statement": "select base_pay, bonus from employee.compensation where id = $1",
            "table": "employee.compensation",
            "rows_returned": 1,
            "role": "hr_mcp_scoped",
        },
    },
    {
        "entry_type": "agent.decision",
        "source_id": "praxis-gateway",
        "correlation_id": INVESTIGATION,
        "agent_id": "hr-copilot/eve",
        "idempotency_key": "seed-04",
        "content": {
            "note": "synthetic sample written by seed_demo.py",
            "action": "Modified",
            "tool": "hr.read_ssn",
            "actor": "eve",
            "redacted": True,
            "output_hash": "sha256:0f1e2d3c4b5a6978",
        },
    },
    {
        "entry_type": "deploy.change",
        "source_id": "ci-pipeline",
        "agent_id": "release-bot",
        "idempotency_key": "seed-05",
        "content": {
            "note": "synthetic sample written by seed_demo.py",
            "status": "succeeded",
            "service": "hr-mcp-server",
            "image": "hr-mcp-server:2026.1209.1",
            "approved_by": "release-bot",
            "tests": "green",
        },
    },
    {
        "entry_type": "agent.decision",
        "source_id": "praxis-gateway",
        "agent_id": "hr-copilot/charlie",
        "idempotency_key": "seed-06",
        "content": {
            "note": "synthetic sample written by seed_demo.py",
            "action": "Allowed",
            "tool": "hr.list_team",
            "actor": "charlie",
            "correlation_note": "no correlation id: some producers do not stamp one",
        },
    },
]


def post(endpoint: str, path: str, payload: dict, token: str = ""):
    req = urllib.request.Request(
        endpoint.rstrip("/") + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def ledger_count(endpoint: str, token: str = "") -> int:
    """How many entries the ledger holds right now (server's own count)."""
    body = fetch_json(endpoint, "/api/entries", params={"page_size": 1}, token=token)
    return int(body.get("total_count", 0))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--endpoint", default=default_endpoint(), help="REST gateway base URL (env LEDGER)")
    ap.add_argument("--token", default=default_token(), help="bearer token, if the gateway requires one (env LEDGER_TOKEN)")
    args = ap.parse_args(argv)

    try:
        before = ledger_count(args.endpoint, args.token)
    except urllib.error.URLError as exc:
        print(f"  cannot reach {args.endpoint}: {exc.reason}", file=sys.stderr)
        print("  is the stack up?  docker compose up -d --wait", file=sys.stderr)
        return 1

    present = 0
    for spec in ENTRIES:
        try:
            _, body = post(args.endpoint, "/api/entries", spec, args.token)
            print(f"  ok      {spec['entry_type']:<16} {spec['source_id']:<16} position {body['chain_position']}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            if exc.code == 409:
                # The ledger answers a reused idempotency key with the original
                # entry, so a rerun adds nothing. Servers that reject instead
                # of returning the original land here.
                present += 1
                print(f"  present {spec['entry_type']:<16} {spec['source_id']:<16} (already recorded)")
            else:
                print(f"  FAILED  {spec['entry_type']}: HTTP {exc.code} {detail[:200]}", file=sys.stderr)
                return 1

    after = ledger_count(args.endpoint, args.token)
    new = max(0, after - before)
    print()
    print(f"  ledger holds {after} entries ({new} new in this run, {after - new} from earlier runs)")
    if present:
        print(f"  {present} rejected as duplicates")
    print(f"  one investigation: {INVESTIGATION} (4 entries, 2 sources)")

    # Offline verification needs every field the hash commits to back from the
    # API. A gateway that predates 0.3.1 drops idempotency_key, so the export
    # would look fine and fail at verification time — say so now instead.
    try:
        sample = fetch_json(args.endpoint, "/api/entries", params={"page_size": 1}, token=args.token)["entries"][0]
    except (KeyError, IndexError):
        sample = None
    if sample is not None and not sample.get("idempotency_key"):
        print()
        print("  WARNING: this gateway omits idempotency_key from /api/entries.", file=sys.stderr)
        print("  The entry hash commits to that field, so the bundle cannot be verified", file=sys.stderr)
        print("  offline. Run the gateway built from ledger 0.3.1 or later:", file=sys.stderr)
        print("    GATEWAY_REF=0.3.1 ./start.sh", file=sys.stderr)
        print("  The six sample entries are written; only verification is blocked.", file=sys.stderr)
        return 1

    print()
    print("  next:")
    print("    ./ledger_export.py --out evidence.json")
    print("    ./ledger_verify.py evidence.json")
    print("    ./ledger_trace.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
