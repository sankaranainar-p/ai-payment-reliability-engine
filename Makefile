PYTHON ?= python3

.PHONY: help lint typecheck verify-manifest test smoke-bench frontend check

help:
	@echo "Available targets:"
	@echo "  make lint            Run ruff across Python source and tests"
	@echo "  make typecheck       Run mypy on pre/"
	@echo "  make verify-manifest Verify SHA-256 and sizes in manifest.sha256"
	@echo "  make test            Run full pytest suite"
	@echo "  make smoke-bench     Run offline benchmark harness on committed fixtures"
	@echo "  make frontend        Lint, test, and build the React frontend"
	@echo "  make check           Run all Python checks (lint, typecheck, manifest, test, smoke-bench)"

lint:
	ruff check pre bench tests scripts tools

typecheck:
	mypy pre

verify-manifest:
	$(PYTHON) scripts/verify_manifest.py

test:
	pytest

smoke-bench:
	$(PYTHON) -m rcaground.bench.run_benchmark --config bench/configs/re1_ob_smoke.yaml

frontend:
	cd frontend && npm run lint && npm test && npm run build

check: lint typecheck verify-manifest test smoke-bench
