[![CI](https://github.com/jkershawrh/are-ledger-quickstart/actions/workflows/ci.yml/badge.svg)](https://github.com/jkershawrh/are-ledger-quickstart/actions/workflows/ci.yml)

# Prove what your agents did
> ✅ Published on [docs.redhat.com/learn/ai-quickstarts](https://www.docs.redhat.com/learn/ai-quickstarts) — part of the **Red Hat AI Quickstart** catalog. Source: `rhpds/showroom` via `ai-quickstart-pub`.

Write agent decisions to a tamper-evident ledger, export them as evidence, and verify that evidence offline.

> **Want this on a cluster instead of a laptop?**
> [Deploy tamper-evident audit trails for AI agent decisions](https://github.com/rh-ai-quickstart/agent-audit-trail)
> is the OpenShift quickstart: the same ledger and the same four tools, plus the
> security review notes you need before calling the output evidence.

## Table of Contents

- [Overview](#overview)
- [Detailed description](#detailed-description)
  - [What an agent can prove](#what-an-agent-can-prove)
  - [What "provable" means here](#what-provable-means-here)
  - [The four tools](#the-four-tools)
  - [Architecture diagrams](#architecture-diagrams)
  - [Where this expands](#where-this-expands)
  - [Honest limits](#honest-limits)
- [Requirements](#requirements)
  - [Minimum hardware requirements](#minimum-hardware-requirements)
  - [Minimum software requirements](#minimum-software-requirements)
  - [Required user permissions](#required-user-permissions)
- [Deploy](#deploy)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Validating the deployment](#validating-the-deployment)
  - [Delete](#delete)
- [Repository structure](#repository-structure)
- [Provenance and versions](#provenance-and-versions)
- [References](#references)
- [Tags](#tags)

## Overview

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

The ledger itself — append-only storage, the hash chain, the proof layer — is
[are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger):
Apache-2.0, open source, runs in your own infrastructure, no account and no
vendor in the trust path. This repository is only the **read side**: the
consumer tooling and the sample data to try it on. It does not carry the ledger
source; `docker compose` pulls the ledger and gateway images that repository
publishes, and the [Provenance and versions](#provenance-and-versions) table
lists every line this repository does vendor.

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

## Detailed description

The producer and the reader are deliberately separate trust domains. A producer
writes an entry through the gateway; a reader exports the entries and re-checks
them with nothing but the bundle. Everything below is about the reader, because
that is the side that has to convince someone else.

### What an agent can prove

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

### What "provable" means here

`ledger_verify.py` recomputes, from the export alone:

| Check | Catches |
|---|---|
| **Hash** — `entry_hash` = SHA-256 over the entry's own fields (V3 canonical form) | Any edit to any hashed field |
| **Links** — each `previous_hash` equals the prior entry's hash | Reordering, splicing, mid-chain deletion |
| **Sequence** — chain positions advance by exactly one | Missing entries inside the bundle |
| **Tip** — the last exported entry matches the tip recorded at export time | Deleting the newest entries, where no successor exists to disagree |

It never contacts the gateway. That is the point: it works air-gapped, and it
still works if the ledger is unavailable, compromised, or lying.

### The four tools

| Tool | Question it answers | Typical owner |
|---|---|---|
| `ledger_export.py` | Give me a portable, verifiable copy of this evidence. | Compliance, legal, incident lead |
| `ledger_verify.py` | Can I trust this copy without asking the server? | External auditor, partner, regulator |
| `ledger_trace.py` | What actually happened in this incident, across systems? | SRE, security, customer support |
| `ledger_siem_tail.py` | Feed every new decision into my detection pipeline. | SecOps, platform engineering |

All four are Python standard library only. There is nothing to install, which
is also why they run unchanged on an air-gapped verifier host.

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

### Architecture diagrams

The flow is three containers and four scripts: producers write through the
gateway, the gateway appends to the hash-chained ledger in PostgreSQL, and the
consumer tools read the REST projection. Only the export step crosses the trust
boundary — verification happens with no server, no database and no network.

```mermaid
flowchart LR
    P[agent / gateway / CI / db audit] -->|REST write| G[gateway :18079]
    G -->|append| L[(ledger + PostgreSQL)]
    L -->|/api/entries| X[ledger_export.py]
    X --> B[evidence.json]
    B --> V[ledger_verify.py: hash, links, sequence, tip]
    L --> T[ledger_trace.py]
    L --> S[ledger_siem_tail.py]
    subgraph offline [no network]
        B
        V
    end
```

![Data flow: producers write through the REST gateway to the hash-chained ledger, the consumer tools read it, and the exported bundle is verified offline](docs/images/architecture.svg)

### Where this expands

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

### Honest limits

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
  affordance: it is published on loopback only. Set `GATEWAY_API_TOKEN` and
  `LEDGER_TOKEN` for anything else.

## Requirements

### Minimum hardware requirements

| Resource | Minimum | Recommended |
|----------|---------|-------------|
| CPU cores | 2 | 4 |
| RAM | 2 GiB | 4 GiB |
| Storage | 3 GiB free | 10 GiB free |
| GPU | Not required | Not required |

The stack is PostgreSQL plus two small services; nothing here runs a model. The
storage figure is the one to watch on a first run: it downloads about 222 MB of
compressed layers for the three amd64 images — 39 MB for the ledger, 64 MB for
the gateway, 119 MB for `postgres:16-alpine` — and the unpacked images take
more than that. On a slow link the pull, not the demo, is what takes the time.

### Minimum software requirements

| Component | Version |
|-----------|---------|
| Python | 3.9 or later (CI runs 3.9, 3.12, 3.13) |
| Docker | 24 or later, **or** Podman 4 or later, with a compose provider |
| bash, curl | Any version that ships with macOS or a current Linux |
| git | Only for the build-from-source fallback in `start.sh` |

No Helm, no `oc`, no cluster, and no package installation: the four consumer
scripts and the test suite are Python standard library only. Apple silicon and
amd64 both work, because both published images are multi-arch indexes.

### Required user permissions

Nothing privileged. The deploying user needs:

- permission to run containers (membership in the `docker` group, or rootless
  Podman), and to bind a loopback port (default `18079`);
- read access to `ghcr.io/jkershawrh` for the two application images, and to
  Docker Hub for `postgres:16-alpine` — unless you build the gateway locally,
  which needs only git and the container engine;
- a bearer token with read scope only if you point the tools at a shared
  gateway instead of this laptop one (`LEDGER_TOKEN`).

No cluster-admin, no database superuser, and no cloud account. The ledger
connects as a role that can insert and read entries but cannot update or delete
them.

## Deploy

### Prerequisites

1. **A container engine with compose**: Docker 24+ with the `docker compose`
   plugin, or Podman 4+ with `podman-compose`.
2. **Python 3.9+** on the path as `python3`.
3. **Network access to `ghcr.io`** on the first run. If the gateway image is not
   published for your tag, `start.sh` clones
   [are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger)
   at that tag and builds it, which needs `git` instead of registry access.
4. **Port `18079` free.** Set `LEDGER_HTTP_PORT` in `.env` or the environment if
   it is not. The default stays clear of the ledger demo's `18099`.

### Installation

One command, once the repository is cloned and the engine is running:

```bash
git clone https://github.com/jkershawrh/are-ledger-quickstart.git
cd are-ledger-quickstart
./demo.sh
```

`demo.sh` is the numbered run below, executed in order, with each command
echoed. It starts the stack, waits for the gateway's `/healthz`, seeds six
synthetic decisions, exports a bundle, verifies it offline, traces one incident
across two systems, and then tampers with a copy of the bundle twice to show the
verifier rejecting it. It stops at the first step that fails and exits with that
step's code. On the machine this repository was measured on, that run takes
about ten seconds once the three images are local; the first run adds the
~222 MB download described in [Requirements](#requirements).

**The ledger is not in this repository.** The stack runs two images published by
[are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger) at
tag `v0.3.1` — the ledger service and its REST gateway. This repository pins
those tags, mounts the schema, and ships the four consumer scripts; nothing here
is a fork of the ledger, and no ledger source is vendored.

The same work, written out:

#### 1. Start a ledger

```bash
./start.sh
export LEDGER=http://127.0.0.1:18079
```

`start.sh` pulls the published ledger and gateway images and waits for the
gateway to answer. If the gateway release is not published yet, it builds one
from the ledger repository — no ledger checkout needed. It prints the `export`
line when the stack is ready.

The gateway must be 0.3.1 or later. Per the ledger project's release notes,
earlier builds leave `idempotency_key` out of `/api/entries`, and the entry hash
commits to that field, so exports from them cannot be verified offline — this
repository starts only the pinned build and has not reproduced that failure
against an older one. `seed_demo.py` checks the version and stops with an
explanation rather than letting you export evidence it cannot verify (see
[Provenance and versions](#provenance-and-versions)).

Prefer compose directly (both images already present)?

```bash
cp .env.example .env        # pins the image tags
docker compose up -d --wait
export LEDGER=http://127.0.0.1:18079
```

Only the gateway is published, on loopback. The database role the ledger
connects with can insert and read entries but cannot update or delete them; the
service verifies that at startup.

#### 2. Write the sample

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

#### 3. Export and verify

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

#### 4. Trace one incident

```bash
./ledger_trace.py
```

```
Correlation (multiple)
  6 entries, 3 source(s), 3 entry type(s)
  sources   ci-pipeline, postgres-audit, praxis-gateway
  window    2026-12-16 15:00:45.839 .. 2026-12-16 15:00:45.874

  2026-12-16 15:00:45.839  praxis-gateway           agent.decision               action=Allowed tool=hr.read_compensation
  2026-12-16 15:00:45.845  praxis-gateway           agent.decision               action=Denied tool=hr.read_ssn
  2026-12-16 15:00:45.860  postgres-audit           db.access                    action=Read
  2026-12-16 15:00:45.866  praxis-gateway           agent.decision               action=Modified tool=hr.read_ssn
  2026-12-16 15:00:45.869  ci-pipeline              deploy.change                status=succeeded
  2026-12-16 15:00:45.874  praxis-gateway           agent.decision               action=Allowed tool=hr.list_team

  Cross-system links (same correlation id, different source_id):
    inc-2026-1209-7f3a: 4 entries
```

One id, two producers, four steps: an allow, a deny, the database read the
allow authorised, and a redaction on the way out. That is the shape to aim
for. When a producer does not stamp a correlation id, the ledger cannot invent
one — the last entry in the sample deliberately has none.

#### 5. Proof that the check bites

`./demo.sh` does this for you. To do it by hand, edit one byte of content in
that bundle:

```
  agent.decision                           INVALID        4 entries  positions 1..4
      - position 2 (d5815434-...): hash mismatch, stored 9e2237b695ccb5b6..., recomputed 76f8b6cc6f4ddc4d...
  VERIFICATION FAILED - do not treat this bundle as evidence.
```

Delete the newest entry — no successor remains to break a link, so the
recorded tip is what catches it:

```
  agent.decision                           INVALID        3 entries  positions 1..3
      - exported tail does not match the recorded chain tip (recorded 34ec78061467b9e7..., got fb0c8ae96f20ca34...)
```

#### No Docker? Verify real captured evidence

The repository ships a real export — 27 `cpex.decision` records produced by a
Praxis gateway from an HR-copilot demo run, receipted into the ledger by the
CPEX adapter:

```bash
./ledger_verify.py fixtures/praxis-evidence.json
```

No server, no container, no network. `./demo.sh --offline` runs that plus the
offline test suite, which uses the same bundle:

```bash
./demo.sh --offline
```

### Validating the deployment

The gates are in the repository, so you do not have to trust this page:

```bash
make test-all            # stage 0 contracts, stage 1 infra, stage 4 budget, stage 5 publication
make test-integration    # the live end-to-end run, then teardown (needs an engine)
```

`make test-all` needs nothing but Python; `make test-integration` is the
end-to-end and will happily delete the stack's data first, because that data is
six synthetic records. Against a running stack, the manual checks are:

```bash
# the gateway is up (the only published port, on loopback)
curl -s http://127.0.0.1:18079/healthz

# a bundle verifies, and a tampered one does not
./ledger_export.py --out evidence.json && ./ledger_verify.py evidence.json; echo "exit=$?"

# the ledger's own view agrees with the export
curl -s "http://127.0.0.1:18079/api/entries?entry_type=agent.decision" | jq '.total_count'
```

The verifier's exit code is the gate: `0` means every chain's hashes, links,
sequence and tip recomputed locally and matched. Anything else means do not
treat the bundle as evidence.

### Delete

```bash
./demo.sh --down          # or: docker compose down -v
```

That removes the three containers and the database volume. Exported bundles are
plain JSON files in the working directory (`evidence.json`, `case.json`,
`q4.json`) and are deliberately not removed — they are the evidence.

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
laptop and on a server. The gateway must be **0.3.1 or later**: by the ledger
project's release notes, earlier builds omit `idempotency_key` from
`/api/entries`, and since the entry hash commits to that field, bundles exported
through them cannot be verified offline. `seed_demo.py` stops with an
explanation if it finds an older gateway, and `start.sh` falls back to building
one from the ledger repository when the image is not published yet.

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

## Repository structure

```
.
├── _common.py                    # shared helpers: pagination + the V3 hash port
├── ledger_export.py              # export a verifiable bundle
├── ledger_verify.py              # verify a bundle offline (exit 0/1/2)
├── ledger_trace.py               # reconstruct one incident across systems
├── ledger_siem_tail.py           # stream new entries as JSON lines
├── seed_demo.py                  # write six synthetic decisions
├── start.sh                      # bring the stack up, wait for /healthz
├── compose.sh                    # resolve this machine's compose provider (one command)
├── demo.sh                       # the README's numbered run, executed
├── Makefile                      # validation stages: make test-all
├── CONTRIBUTING.md               # how to change this, and what deviates
├── docker-compose.yml            # postgres + ledger + gateway
├── .env.example                  # the image pins and the port
├── schema/                       # vendored migrations, applied by initdb
│   ├── 001_init.sql ... 008_widen_columns.sql
│   └── 009_permissions.sql       # the restricted ledger_app role
├── fixtures/
│   └── praxis-evidence.json      # a real 27-record export
├── docs/
│   └── images/
│       └── architecture.svg      # the diagram above
├── tests/                        # standard library only
│   ├── test_offline_verify.py    # stage 0: hash, links, tip, exit codes
│   ├── test_stack_definition.py  # stage 1: pins, mounts, ports, secrets
│   ├── test_claim_registry.py    # audits this page's numbers
│   ├── claim_registry.yaml       # every public number and its evidence
│   ├── validation_matrix.yaml    # which stage gates what
│   ├── benchmark_rubric.yaml     # the one budgeted operation
│   ├── benchmarks/
│   │   └── test_verify_budget.py # stage 4
│   └── publication/
│       └── test_readme.py        # stage 5: README shape, tags, links
└── .github/workflows/ci.yml      # CI: the offline stages, plus lint and compose
```

## References

- [are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger) --
  the ledger itself: append-only storage, the hash chain, the proof layer, and
  the REST gateway. This repository consumes it and does not reimplement it.

- [Deploy tamper-evident audit trails for AI agent decisions](https://github.com/rh-ai-quickstart/agent-audit-trail) --
  the OpenShift quickstart for the same ledger and the same four tools, with the
  security review notes a production deployment needs.

- [Dead Simple Signing Envelope (DSSE)](https://github.com/secure-systems-lab/dsse) --
  the signature envelope the ledger's proof layer is shaped after. Verifying
  signatures against `signer_key_reference` is the step that turns "these bytes
  are unchanged" into "this named writer wrote them".

- [JSON Canonicalization Scheme (RFC 8785)](https://www.rfc-editor.org/rfc/rfc8785) --
  the problem the canonical entry form solves: two serializers, two byte
  sequences, one hash that no longer matches.

- [SHA-256 (FIPS 180-4)](https://csrc.nist.gov/pubs/fips/180-4/upd1/final) --
  the digest behind `entry_hash` and the chain links.

## Tags

- **Title:** Prove what your agents did
- **Description:** Write agent decisions to a tamper-evident ledger, export them as evidence, and verify that evidence offline.
- **Industry:** Banking and securities
- **Product:** Podman
- **Use case:** Security, compliance, audit
- **Partner:** Intel
- **Contributor org:** Red Hat