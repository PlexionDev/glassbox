# PERMIT command contract.
#   make setup        install pinned Python (uv) and Node (npm ci) dependencies; install git hooks
#   make data         download every dataset from its authoritative source -> data/processed/
#   make data FIXTURES=1   same pipeline, reading the small offline extracts in data/sample/
#   make test         Python + TypeScript test suites (network disabled)
#   make app          run the tool for the demo states, Pennsylvania and New Hampshire (CLI until the web app)
#   make all          setup + data + test + app
#   make validate     re-measure the eligible-lots method against parcel counts
#   make rules-check  the Rules Gate (RULES-GATE.md §4a)
# No API keys are needed for any target.

.PHONY: setup data test app all rules-check validate clean

# Optional local settings (never committed); nothing in them is required.
-include .env
export PERMIT_CONTACT_EMAIL

FIXTURES ?= 0
PIPELINE_FLAGS := $(if $(filter 1,$(FIXTURES)),--fixtures,)

setup:
	uv sync --frozen
	npm ci --no-audit --no-fund
	@if [ -d .git ]; then git config core.hooksPath .githooks && echo "git hooks installed (.githooks)"; fi

data:
	uv run --frozen python -m pipeline.run $(PIPELINE_FLAGS)

test:
	uv run --frozen pytest
	npx --no-install tsc --noEmit
	npm test --silent

app:
	node cli/run.ts --state 42
	node cli/run.ts --state 33

all: setup data test app

# Re-measure the eligible-lots ratio and its error against parcel counts (D-042).
validate:
	uv run --frozen python -m pipeline.eligible_lots
	uv run --frozen python -m pipeline.zoning_siblings

rules-check:
	uv run --frozen python tools/rules_check.py

clean:
	rm -rf data/raw data/processed outputs
