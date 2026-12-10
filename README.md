# Prove what your agents did

Five minutes, one compose file, no cloud account: start a ledger, write six
sample agent decisions, export them as evidence, and verify that evidence on a
machine that cannot reach the ledger.

The ledger itself — append-only storage, the hash chain, the proof layer — is
[are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger):
Apache-2.0, open source, runs in your own infrastructure, no account and no
vendor in the trust path. This repository is only the **read side**: the
consumer tooling and the sample data to try it on.

> **Want this on a cluster instead of a laptop?**
> [Deploy tamper-evident audit trails for AI agent decisions](https://github.com/rh-ai-quickstart/agent-audit-trail)
> is the OpenShift quickstart: the same ledger and the same four tools, plus the
> security review notes you need before calling the output evidence.

```text
agent / gateway / CI / database audit
              │  writes an entry
              ▼
      ledger (hash-chained, tamper-evident)
              │  /api/entries
              ▼
   ledger_export.py ──► evidence.json ──► ledger_verify.py   (offline)
                    └─► ledger_trace.py  (one incident, many systems)
                    └─► ledger_siem_tail.py  (JSON lines into a SIEM)
```

## The business problem

An autonomous agent read a customer record, moved money, deployed a service or
answered a customer. Now someone asks what it did — an auditor, a regulator, a
lawyer, a customer, or your own incident team. The answer comes from
application logs: mutable, spread across vendors, and trusted only because
nobody has challenged them yet.

| Where it hurts | What it looks like today |
|---|---|
| **Audit and certification** | Weeks of evidence gathering, dashboard screenshots, findings for gaps nobody can reconstruct |
| **Incident response** | "The log says the agent was denied" — with nothing proving the log was not edited afterwards |
| **Disputes and liability** | No way to show a third party what was authorised, by whom and when, without handing over your systems |

A regulated operator has this as an explicit external requirement. Everyone
else has it as an incident, a dispute, or a customer asking for proof. The
ledger answers with evidence a third party can verify **offline**, holding
nothing but the export and a public key.

## What an agent can prove

The ledger does not care what the agent is. It cares that the producer stamps
consistent identifying fields, so a later reader can ask one question and get
one answer.

| Agent pattern | What lands in the ledger |
|---|---|
| Tool-calling copilot | Every allow / deny / modify, with the policy reason and the tool arguments |
| Multi-agent orchestration | Delegation and handoff events, with requesting and receiving agent ids |
| Retrieval / RAG | Which corpus documents and versions informed an answer, plus an input hash |
| Coding and release agents | Proposed change, approver, test evidence, deploy outcome |
| Operations / runbook agents | Restarts, config changes and remediations, in order |
| Customer-facing agents | Commitments, escalations and refusals |
| Finance / payment agents | Authorisation chain, amount, counterparty, policy verdict |
| Data and model pipelines | Artifact hashes, model versions and dataset revisions |

Two properties do the work, and both are structural rather than marketing:

1. The entry hash commits to **every** identifying field — content, actor,
   source, correlation and idempotency ids, input hash, and the writer's
   signature bytes. An edited copy cannot be made to verify.
2. Chains are linked and anchored **per chain**, and correlation ids are
   producer-neutral, so different systems writing different entry types stay
   independently verifiable *and* joinable.

## What "provable" means here

`ledger_verify.py` recomputes, from the export alone:

| Check | Catches |
|---|---|
| **Hash** — `entry_hash` = SHA-256 over the entry's own fields (V3 canonical form) | Any edit to any hashed field |
| **Links** — each `previous_hash` equals the prior entry's hash | Reordering, splicing, mid-chain deletion |
| **Sequence** — chain positions advance by exactly one | Missing entries inside the bundle |
| **Tip** — the last exported entry matches the tip recorded at export time | Deleting the newest entries, where no successor exists to disagree |

It never contacts the gateway. That is the point: it works air-gapped, and it
still works if the ledger is unavailable, compromised, or lying.

## Five-minute run

Requires Docker or Podman with a compose provider, plus Python 3.9+ (standard
library only — nothing to `pip install`).

### 1. Start a ledger

```bash
./start.sh
export LEDGER=http://127.0.0.1:18079
```

`start.sh` pulls the published ledger and gateway images and waits for the
gateway to answer. If the gateway release is not published yet, it builds one
from the ledger repository — no ledger checkout needed. It prints the `export`
line when the stack is ready.

The gateway must be 0.3.1 or later: earlier builds leave `idempotency_key` out
of `/api/entries`, and the entry hash commits to that field, so exports from
them cannot be verified offline. `seed_demo.py` checks this and stops with an
explanation rather than letting you export unverifiable evidence (see
**Provenance**).

Prefer compose directly (both images already present)?

```bash
cp .env.example .env        # pins the image tags
docker compose up -d --wait
export LEDGER=http://127.0.0.1:18079
```

Only the gateway is published, on loopback. Port in use? Set `LEDGER_HTTP_PORT`
in `.env` or the environment (the default 18079 stays clear of the ledger
demo's 18099). The database role the ledger connects with can insert and read
entries but cannot update or delete them; the service verifies that at startup.

### 2. Write the sample

```bash
./seed_demo.py
```

```
  ok      agent.decision   praxis-gateway   position 1
  ok      agent.decision   praxis-gateway   position 2
  ok      db.access        postgres-audit   position 1
  ok      agent.decision   praxis-gateway   position 3
  ok      deploy.change    ci-pipeline      position 1
  ok      agent.decision   praxis-gateway   position 4

  ledger holds 6 entries (6 new in this run, 0 from earlier runs)
  one investigation: inc-2026-1209-7f3a (4 entries, 2 sources)
```

The six records are **synthetic and say so in their content**. They exist to
give you something to read: four share one correlation id across two systems,
which is the interesting case. Every entry carries an idempotency key, so
running the seed again adds nothing (`0 new in this run`).

### 3. Export and verify

```bash
./ledger_export.py --out evidence.json
./ledger_verify.py evidence.json
```

```
wrote evidence.json
  entries          6 (server reported 6)
  complete         yes
  agent.decision                                  4 entries  positions 1..4
  db.access                                       1 entries  positions 1..1
  deploy.change                                   1 entries  positions 1..1

Bundle verification (offline)
  source endpoint  http://127.0.0.1:18079
  filters          (none - full ledger)
  entries          6 (server reported 6)
  complete export  yes

  agent.decision                           VALID          4 entries  positions 1..4
  db.access                                VALID          1 entries  positions 1..1
  deploy.change                            VALID          1 entries  positions 1..1

  All chains verified: hashes and links recomputed locally, tail matches recorded tip.
  Note: writer signatures are covered by the hash but not cryptographically
  checked here (that needs the key named by signer_key_reference).
```

Exit codes are CI-friendly: `0` verified, `1` failed, `2` unusable bundle. A
verifier that cannot check something fails; it does not pass quietly.

### 4. Trace one incident

```bash
./ledger_trace.py
```

```
Correlation (multiple)
  6 entries, 3 source(s), 3 entry type(s)
  sources   ci-pipeline, postgres-audit, praxis-gateway
  window    2026-12-09 18:20:56.614 .. 2026-12-09 18:20:56.752

  2026-12-09 18:20:56.614  praxis-gateway           agent.decision               action=Allowed tool=hr.read_compensation
  2026-12-09 18:20:56.725  praxis-gateway           agent.decision               action=Denied tool=hr.read_ssn
  2026-12-09 18:20:56.731  postgres-audit           db.access                    action=Read
  2026-12-09 18:20:56.742  praxis-gateway           agent.decision               action=Modified tool=hr.read_ssn
  2026-12-09 18:20:56.747  ci-pipeline              deploy.change                status=succeeded
  2026-12-09 18:20:56.752  praxis-gateway           agent.decision               action=Allowed tool=hr.list_team

  Cross-system links (same correlation id, different source_id):
    inc-2026-1209-7f3a: 4 entries
```

One id, two producers, four steps: an allow, a deny, the database read the
allow authorised, and a redaction on the way out. That is the shape to aim
for. When a producer does not stamp a correlation id, the ledger cannot invent
one — the last entry in the sample deliberately has none.

### 5. Proof that the check bites

Edit one byte of content in that bundle:

```
  agent.decision                           INVALID        4 entries  positions 1..4
      - position 2 (803484db-...): hash mismatch, stored 4679925b..., recomputed 7ef88942...
  VERIFICATION FAILED - do not treat this bundle as evidence.
```

Delete the newest entry — no successor remains to break a link, so the
recorded tip is what catches it:

```
  agent.decision                           INVALID        3 entries  positions 1..3
      - exported tail does not match the recorded chain tip (recorded 6956a3a8..., got 9d0f8bb3...)
```

### No Docker? Verify real captured evidence

The repository ships a real export — 27 `cpex.decision` records produced by a
Praxis gateway from an HR-copilot demo run, receipted into the ledger by the
CPEX adapter:

```bash
./ledger_verify.py fixtures/praxis-evidence.json
```

No server, no container, no network. The same bundle backs the offline test
suite:

```bash
python3 -m unittest discover -s tests -v
```

## The tools

| Tool | Question it answers | Typical owner |
|---|---|---|
| `ledger_export.py` | Give me a portable, verifiable copy of this evidence. | Compliance, legal, incident lead |
| `ledger_verify.py` | Can I trust this copy without asking the server? | External auditor, partner, regulator |
| `ledger_trace.py` | What actually happened in this incident, across systems? | SRE, security, customer support |
| `ledger_siem_tail.py` | Feed every new decision into my detection pipeline. | SecOps, platform engineering |

`ledger_export.py` filters mirror the REST query contract: `--entry-type`,
`--source-id`, `--agent-id`, `--correlation-id`, `--from-ts`, `--to-ts`. The
bundle records the filters, the server's own `total_count`, and per-chain
first/last position plus tip hash, so a reader can tell a short read from a
clean one.

```bash
# one investigation
./ledger_export.py --correlation-id inc-2026-1209-7f3a --out case.json

# a compliance window
./ledger_export.py --from-ts 1765000000000 --to-ts 1765600000000 --out q4.json
```

`ledger_siem_tail.py` emits one JSON object per line with a `derived` block
that marks plausible denials, kept separate from ledger data so nobody
mistakes a guess for evidence:

```bash
./ledger_siem_tail.py --follow \
  | jq -c 'select(.derived.denied) | {chain:.derived.chain, pos:.derived.position, src:.derived.source_id}'
```

## Where this expands

Each step is additive and useful on its own:

| Expansion | What it adds | Who asks for it |
|---|---|---|
| **Shadow one real producer** | Point an agent or gateway at the ledger; keep these tools | Evidence with no operational risk |
| **Detection** | Tail into your SIEM; alert on `/api/verify` and chain-integrity | Tamper and denial alerting |
| **First external audit** | Export a window; hand over bundle plus the writer's public key | An auditor verifies without access |
| **Cross-system correlation** | Stamp one id in every producer | Incident reconstruction across vendors |
| **Signature checking** | Verify DSSE signatures against `signer_key_reference` | Proof of *who* wrote, not just what |
| **Record-level receipts** | Per-entry proof an outside party can check | Customers, suppliers, disclosure |
| **Long retention** | Keep bundles verifiable after the live database ages out | Legal hold, long-horizon audit |

Two things need real engineering before an external audit, and this repository
does not pretend otherwise: **key custody** (who holds the signing key, how it
rotates, how verifiers get it) and **retention** (how long bundles stay
verifiable once the live store is gone).

## Honest limits

- **Tamper-evident, not tamper-proof.** An edited or truncated bundle fails
  verification, but someone with database or volume access can rewrite history
  before you export, and the result verifies clean. The guarantee is real only
  relative to a copy of the chain tip you hold somewhere the ledger's
  administrators do not control. That, and the rest of the trust boundary, is
  spelled out in the
  [OpenShift quickstart's security section](https://github.com/rh-ai-quickstart/agent-audit-trail#security-considerations).
- **Windowed exports are windowed.** `--from-ts/--to-ts` records the tip
  *within the window*; deleting newer entries later is invisible to that
  bundle. Export unbounded, or re-verify against live `/api/verify`, when
  truncation detection is the point.
- **Writer signatures are hashed, not validated.** The bundle proves bytes are
  unchanged since writing. Proving *who* wrote them needs the key named by
  `signer_key_reference` — a step a production consumer adds.
- **Correlation is producer-supplied.** No id stamped upstream, no cross-system
  join.
- **The SIEM feed is at-least-once.** Deduplicate on `entry_id`, or on
  `(entry_type, chain_position)`, which is unique per chain.
- **`content_raw` is required.** Exporting with `include_content_raw=false`
  halves response size but makes offline re-hashing impossible; the verifier
  refuses rather than pretending.
- **The gateway is unauthenticated by default here.** That is a laptop
  affordance. Set `GATEWAY_API_TOKEN` and `LEDGER_TOKEN` for anything else.

## Provenance and versions

Everything this repository did not write is pinned and listed, so you can see
exactly what you are trusting:

| Path | Where it comes from |
|---|---|
| `_common.py`, `ledger_*.py` | `examples/consumers/` in [are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger), unchanged except `_common.DEFAULT_ENDPOINT`, which points at this stack's port 18079 instead of the demo's 18099 |
| `seed_demo.py` | This repository (sample data only) |
| `schema/001..008` | `migrations/` in are-immutable-ledger |
| `schema/009_permissions.sql` | `demo/postgres-init/03-permissions.sql` — the restricted `ledger_app` role |
| `fixtures/praxis-evidence.json` | A real export from the `demo/praxis-audit` run (27 records) |
| `LEDGER_IMAGE` | `ghcr.io/jkershawrh/are-immutable-ledger:0.3.1` — built from the repository's `Dockerfile` at tag `v0.3.1` |
| `GATEWAY_IMAGE` | `ghcr.io/jkershawrh/are-ledger-gateway:0.3.1` — built from `api/Dockerfile` at the same tag |

Both are multi-arch indexes (`linux/amd64`, `linux/arm64`) published by the
ledger repository's release workflow, labelled with
`org.opencontainers.image.{source,version,revision}`. Inspect them with
`podman manifest inspect` or `docker buildx imagetools inspect` before trusting
the pins.

Upstream migrations 009 and 010 are not vendored, because they are no-ops on a
database this stack creates: 009 only converts a legacy hex `writer_signature`
column, and 010 backfills chain-tip anchors for entries that predate them. A
fresh schema starts as `bytea` with empty tips, so the role file can run at init
time. (`schema/009_permissions.sql` here is the demo's role bootstrap, not
upstream migration 009.)

The tag is the same for both images, so the same `docker compose up` works on a
laptop and on a server. The gateway must be **0.3.1 or later**:
earlier builds omit `idempotency_key` from `/api/entries`, and since the entry
hash commits to that field, bundles exported through them cannot be verified
offline. `seed_demo.py` stops with an explanation if it finds an older gateway,
and `start.sh` falls back to building one from the ledger repository when the
image is not published yet.

v0.3.1 changed `api/`, `demo/` and the docs but not `src/`, so the ledger
service binary at 0.3.1 is the same code as 0.3.0. The tag matters anyway: it
is the release that ships the gateway fix above, and pinning both images to one
version is what makes the provenance table above a single line to check.

To pin a gateway you built yourself:

```bash
git clone https://github.com/jkershawrh/are-immutable-ledger && cd are-immutable-ledger
podman build -f api/Dockerfile -t are-ledger-gateway:0.3.1 .
cd -   # back here
GATEWAY_IMAGE=are-ledger-gateway:0.3.1 docker compose up -d --wait
```

Updating to a new ledger release means re-vendoring `schema/` and the four
scripts from the same tag, and bumping `.env.example`.

## License

Apache-2.0, same as the ledger.
