# Contributing to are-ledger-quickstart

This quickstart is the **read side** of a tamper-evident ledger: write agent
decisions, export them as a bundle, verify the bundle with no server and no
network. The value is the offline verification path. A change that makes the
verifier pass on a bundle it cannot actually check is a regression, not a
feature — the exit code is the product.

## Before you open a PR

```bash
make test-all            # stages 0, 1, 4, 5 — needs nothing but python3
make test-integration    # stage 3 — needs a container engine and pulls images
make lint                # ruff, the same selection CI enforces
```

`make test-all` installs nothing: the suite is Python standard library only,
and CI fails the build if any file under `tests/` imports a third party. Keep
it that way. If you think a test needs a dependency, the test is probably
reaching for a mock where a real exported bundle would be more honest.

## Code style

- Python: `ruff check --select F401,F841 --line-length 100` must pass. Both
  the consumer scripts and the tests are standard library only, Python 3.9+
  (CI runs 3.9, 3.12 and 3.13), so no `match`, no `X | Y` annotations at
  runtime, and no `tomllib`.
- Shell (`demo.sh`, `start.sh`): `bash -n` must pass. CI runs that, not
  `shellcheck` — see the deviations table for why.
- SQL: `schema/` mirrors upstream migrations and is append-only. Never edit a
  numbered file; adding a file means re-vendoring from the matching ledger tag
  and saying so in the README's provenance table.
- Markdown: the README's shape is gated by `tests/publication/test_readme.py`.
  If you add a section, add it to the table of contents in the same commit.

## What lives where

- `ledger_export.py`, `ledger_verify.py`, `ledger_trace.py`,
  `ledger_siem_tail.py` — the four consumer tools. Vendored from
  `examples/consumers/` in [are-immutable-ledger](https://github.com/jkershawrh/are-immutable-ledger);
  change them upstream first.
- `_common.py` — pagination plus the V3 hash port. The only local edit is the
  default endpoint (port 18079 instead of the ledger demo's 18099).
- `seed_demo.py` — the six synthetic decisions. Sample data only; no logic.
- `schema/` — migrations applied by `initdb`, plus the restricted `ledger_app`
  role.
- `fixtures/praxis-evidence.json` — a real 27-record export; the fixture every
  offline test runs against.
- `tests/` — stages 0, 1, 4 and 5, plus the matrices that name which stage
  gates what.

## Changing the verifier

1. Add a test in `tests/test_offline_verify.py` that fails on the current code.
2. Keep the exit-code contract: `0` verified, `1` verification failed, `2`
   unusable bundle. Nothing may downgrade "cannot check" to "passes".
3. If the change touches the hash, it is a new `hash_version`, not a tweak.
   Bundles exported under the old version must keep verifying.
4. If you make a measurement, add it to `tests/claim_registry.yaml` with the
   file and date that produced it, or mark it `verified: false` and say why.

## Adding a consumer tool

1. Inherit `default_endpoint()` / `default_token()` from `_common.py`.
2. Accept `--out FILE` so its output is pipeable, and document exit codes in
   the module docstring.
3. Add an offline test against `fixtures/praxis-evidence.json`.
4. Name it in the README's tool table and in `Repository structure`.

## Reporting issues

Include the gateway image tag, the output of `curl -s $LEDGER/healthz`, and the
exact command with its output. If verification failed, include the entry ids on
both sides of the break — not the full payloads, which may hold customer data.

## Deliberate deviations from the factory quickstart shape

This repository does not carry the full factory layout. Each deviation is
listed with its reason and whether it is a decision or outstanding work, so a
reader can tell the difference. A deviation nobody wrote down is a bug.

| Deviation | Reason | Status |
|---|---|---|
| No Helm chart, no `openshift/` manifests, no `oc`/`kustomize` targets | The stack is a laptop stack: three containers and a compose file. The cluster path for the same ledger is the sibling quickstart, [agent-audit-trail](https://github.com/rh-ai-quickstart/agent-audit-trail), which carries the kustomize deployment and the security review notes. Duplicating it here would create two manifests to keep in step and no second thing to prove. | Decided |
| The ledger is not vendored | `are-immutable-ledger` is a separate repository and the actual product. This repository pins its two published images and vendors only the consumer scripts and schema it needs. Vendoring the service would make the provenance table a fiction and the pins meaningless. | Decided |
| Stage 2 (unit/technique) is folded into stage 0 | The units under test are the hash port and the chain walk, and the honest fixture for both is a real exported bundle, not a mock. A second directory would add a layer without adding an assertion. `make status` still prints the stage map, with 2 marked as part of 0. | Decided |
| No `pytest`, and no test dependencies at all | The quickstart's promise is that nothing needs installing, and CI enforces it by grepping for third-party imports. `unittest` is enough for contract, budget and publication checks; a runner that has to be installed would contradict the thing being tested. | Decided |
| No live-stack job in CI | Stage 3 pulls two published images from `ghcr.io` at run time. A CI job that fails when a registry is slow, or when an image is briefly unpublished, teaches people to ignore red. The job that runs everywhere is `make test-all`; the live run is `make test-integration`, run by a person, and its commands are the README's numbered steps. | Decided |
| No benchmark harness beyond the verifier's time budget | There is no model and no throughput claim to defend. The one operation with a cost that matters — verifying a bundle on an air-gapped host — is budgeted in `tests/benchmarks/test_verify_budget.py` and recorded in `benchmark_rubric.yaml`. Inventing latency numbers for a demo stack would be fabrication. | Decided |
| `docs/images/` carries a diagram and no product screenshot | The interface here is the terminal: the commands, the verifier's per-chain table, and the exit code. A browser screenshot would show something this repository does not ship. The diagram is hand-authored SVG so it can be reviewed as text. | **Outstanding** |
| The gateway is unauthenticated by default | A laptop affordance, and the reason `docker-compose.yml` binds it to `127.0.0.1` and a stage 1 test fails if that binding changes. Setting `GATEWAY_API_TOKEN` and `LEDGER_TOKEN` is documented for anything shared; a token flow with rotation belongs in the cluster quickstart, where there is an identity provider to point at. | Decided |
| `shellcheck` is not run in CI | The runner does not install it, and adding a tool install to a repository whose selling point is "nothing to install" costs more than it buys for two scripts. CI runs `bash -n`, which catches syntax; `shellcheck` is a pre-merge check if you have it. | Decided |
| No `tests/integration/` directory in the repository | Stage 3 is `demo.sh` itself, invoked by `make test-integration`. A copy of the same six steps in Python would drift from the script the README tells readers to run. The gate is that the script exits non-zero when any step's own assertion fails. | Decided |
