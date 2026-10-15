# PERMIT command contract.
#   make setup        install pinned Python (uv) and Node (npm ci) dependencies; install git hooks
#   make data         download every dataset from its authoritative source -> data/processed/
#   make data FIXTURES=1   same pipeline, reading the small offline extracts in data/sample/
#   make test         Python + TypeScript test suites (network disabled)
#   make app          run the tool for the demo states, Pennsylvania and New Hampshire (CLI until the web app)
#   make all          setup + data + test + app
#   make validate     cross-validation on the tuning sets: hide-one-county / hide-one-state errors, maps of misses (D-057)
#   make final-accuracy   score the locked ~20% test set once and publish the accuracy figure (D-057)
#   make rules-check  the Rules Gate (RULES-GATE.md §4a)
# No API keys are needed for any target.

.PHONY: setup data test app all rules-check validate final-accuracy clean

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
	uv run --frozen python -m pipeline.crossval lock
	uv run --frozen python -m pipeline.eligible_lots
	uv run --frozen python -m pipeline.zoning_siblings
	uv run --frozen python -m pipeline.fee_validation
	node cli/calibrate-sigma.ts
	uv run --frozen python -m pipeline.miss_maps

# Score the locked test set ONCE and publish the accuracy figure (D-057). Refuses if already scored.
final-accuracy:
	uv run --frozen python -m pipeline.final_accuracy

rules-check:
	uv run --frozen python tools/rules_check.py

clean:
	rm -rf data/raw data/processed outputs
