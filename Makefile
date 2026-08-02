.DEFAULT_GOAL := help
.PHONY: help install format lint typecheck test schema schema-check check clean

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

schema: ## Regenerate the committed JSON Schema for the project format
	uv run python scripts/generate_schema.py

schema-check: ## Fail if the committed JSON Schema is out of date
	uv run python scripts/generate_schema.py --check

check: lint typecheck test schema-check ## Everything CI runs

clean: ## Remove caches and build output
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov dist build
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
