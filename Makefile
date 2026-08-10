.DEFAULT_GOAL := help
.PHONY: help install format lint typecheck test coverage-per-package schema schema-check check clean

COVERAGE_FLOOR := 90

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Create the virtualenv and install every workspace package
	uv sync

format: ## Rewrite code to the canonical format
	uv run ruff format .
	uv run ruff check --fix .

lint: ## Check formatting and lint rules without rewriting
	uv run ruff format --check .
	uv run ruff check .

typecheck: ## Run mypy in strict mode
	uv run mypy

test: ## Run the test suite with coverage
	uv run pytest --cov --cov-report=term-missing
	@$(MAKE) --no-print-directory coverage-per-package

coverage-per-package: ## Enforce the coverage floor on each package, not just the total
	@# A single global floor lets a well-tested package hide an untested one: dps.core at 100%
	@# masked dps.plugin_sdk.sources at 55% and the gate stayed green.
	@for pkg in core plugin_sdk validation recommendation generation backend api cli; do \
		printf '  dps.%-11s ' "$$pkg"; \
		uv run coverage report --include="*/dps/$$pkg/*" --fail-under=$(COVERAGE_FLOOR) \
			--format=total 2>/dev/null \
			|| { echo "FAILED: below the $(COVERAGE_FLOOR)% floor"; exit 1; }; \
	done

schema: ## Regenerate the committed JSON Schema and OpenAPI schema
	uv run python scripts/generate_schema.py
	uv run python scripts/generate_openapi.py

schema-check: ## Fail if either committed schema is out of date
	uv run python scripts/generate_schema.py --check
	uv run python scripts/generate_openapi.py --check

check: lint typecheck test schema-check ## Everything CI runs

clean: ## Remove caches and build output
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov dist build
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
