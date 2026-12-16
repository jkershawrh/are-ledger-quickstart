# are-ledger-quickstart — validation stages
#
# CDD → TDD → EDD: each stage gates the next. `make test-all` runs the stages
# that need nothing but Python, in order; `make test-integration` is the live
# end-to-end and needs a container engine (see CONTRIBUTING.md for why it is
# not part of test-all).
#
# The offline stages install nothing: the suite is Python standard library
# only, which is the same promise the quickstart makes to a reader. `make lint`
# is the exception — it needs ruff, and CONTRIBUTING says so.

QUICKSTART_NAME ?= are-ledger-quickstart
PYTHON ?= python3
UNITTEST ?= $(PYTHON) -m unittest
COMPOSE ?= $(shell ./compose.sh)

.PHONY: help test-all test test-contracts test-infra test-integration \
        test-benchmarks test-publication audit-claims status \
        build compose-up compose-down deploy delete seed export verify trace \
        lint clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ── Stage 0: Contracts (CDD) ─────────────────────────────────────────
test: ## Stage 0 — offline contract suite: hash, chain links, tip, exit codes
	$(UNITTEST) discover -s tests -v

test-contracts: test ## Stage 0 — alias for `test` (the contract stage)

# ── Stage 1: Infrastructure ──────────────────────────────────────────
test-infra: ## Stage 1 — stack definition: compose renders, pins agree, schema mounted
	@echo "=== compose file renders ==="
	$(COMPOSE) config --quiet
	$(UNITTEST) discover -s tests -p 'test_stack_definition.py' -v

# ── Stage 2: Unit / Technique (TDD) ──────────────────────────────────
# Folded into stage 0: the unit under test here is the hash port and the chain
# walk, and the honest fixture for both is a real exported bundle. See
# CONTRIBUTING.md, "deliberate deviations".

# ── Stage 3: Integration (EDD) ───────────────────────────────────────
test-integration: ## Stage 3 — live end-to-end: stack up, seed, export, verify, tamper, down
	@echo "=== clean slate ==="
	-./demo.sh --down
	@echo "=== the live run, as the README spells it out ==="
	./demo.sh --local
	@echo "=== teardown ==="
	./demo.sh --down
	@echo "Stage 3: GREEN — the README's commands ran against a live stack"

# ── Stage 4: Benchmarks (BDD) ────────────────────────────────────────
test-benchmarks: ## Stage 4 — the one budgeted operation, per tests/benchmark_rubric.yaml
	$(UNITTEST) discover -s tests/benchmarks -v

# ── Stage 5: Publication ─────────────────────────────────────────────
test-publication: ## Stage 5 — README shape, tags, links, dependency naming
	$(UNITTEST) discover -s tests/publication -v

# ── Aggregates ────────────────────────────────────────────────────────
test-all: ## Run every offline stage sequentially (gated)
	@echo "=========================================="
	@echo "  $(QUICKSTART_NAME) — validation matrix"
	@echo "=========================================="
	@$(MAKE) -s test-contracts  && echo "Stage 0: Contracts   OK" || (echo "Stage 0: Contracts   FAILED" && exit 1)
	@$(MAKE) -s test-infra      && echo "Stage 1: Infra       OK" || (echo "Stage 1: Infra       FAILED" && exit 1)
	@$(MAKE) -s test-benchmarks && echo "Stage 4: Benchmarks  OK" || (echo "Stage 4: Benchmarks  FAILED" && exit 1)
	@$(MAKE) -s test-publication && echo "Stage 5: Publication OK" || (echo "Stage 5: Publication FAILED" && exit 1)
	@echo ""
	@echo "OFFLINE STAGES GREEN — stage 3 needs an engine: make test-integration"

audit-claims: ## Audit tests/claim_registry.yaml for claims without evidence
	$(UNITTEST) discover -s tests -p 'test_claim_registry.py' -v

status: ## Print one line per stage, with its command
	@printf '%-8s %-22s %s\n' STAGE TARGET WHAT
	@printf '%-8s %-22s %s\n' 0 test-contracts 'hash, chain links, tip, exit codes (offline)'
	@printf '%-8s %-22s %s\n' 1 test-infra 'compose renders, pins agree, schema mounted (offline)'
	@printf '%-8s %-22s %s\n' 2 test-contracts 'folded into stage 0: the hash port and chain walk'
	@printf '%-8s %-22s %s\n' 3 test-integration 'stack up -> seed -> export -> verify -> tamper -> down'
	@printf '%-8s %-22s %s\n' 4 test-benchmarks 'verifier time on the shipped 27-entry bundle'
	@printf '%-8s %-22s %s\n' 5 test-publication 'README shape, tags, links, ledger dependency named'
	@printf '%-8s %-22s %s\n' all test-all 'stages 0, 1, 4, 5 — the ones CI runs'

# ── Run ───────────────────────────────────────────────────────────────
seed: ## Write the six sample decisions into a running stack
	$(PYTHON) seed_demo.py

export: ## Export the whole ledger to evidence.json
	$(PYTHON) ledger_export.py --out evidence.json

verify: ## Verify the shipped real export, offline
	$(PYTHON) ledger_verify.py fixtures/praxis-evidence.json

trace: ## Show the cross-system correlations in a running stack
	$(PYTHON) ledger_trace.py

deploy: ## Run the README's numbered steps against a live stack
	./demo.sh --local

delete: ## Remove the stack and its data
	./demo.sh --down

build: ## Pull the three images the stack uses
	$(COMPOSE) pull

compose-up: ## Start the stack (same as ./demo.sh, without the tour)
	./start.sh

compose-down: ## Stop the stack and delete its data
	./demo.sh --down

lint: ## Lint Python (ruff; the selection CI enforces)
	$(PYTHON) -m ruff check . --select F401,F841 --line-length 100

clean: ## Remove caches and local exports
	rm -rf __pycache__ tests/__pycache__ .pytest_cache evidence.json case.json q4.json
