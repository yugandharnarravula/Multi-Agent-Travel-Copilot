# Multi-Agent Travel Copilot — developer entrypoints.
# All Python commands run through the project virtualenv.

PY := .venv/bin/python
PYTEST := .venv/bin/pytest
RUFF := .venv/bin/ruff
MYPY := .venv/bin/mypy

.PHONY: help install test test-live lint fmt types eval bench run up down demo

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

install: ## Sync runtime + dev dependencies into .venv
	VIRTUAL_ENV=$(PWD)/.venv uv sync --dev

test: ## Run unit tests (no live API calls)
	$(PYTEST) -m "not live"

cov: ## Run tests with coverage (fails under 80% on agent/tools/utils)
	$(PYTEST) -m "not live" --cov=agent --cov=tools --cov=utils --cov-report=term-missing --cov-fail-under=80

audit: ## Scan dependencies for known vulnerabilities
	.venv/bin/pip-audit || true

test-live: ## Run every test including live API calls (needs keys)
	$(PYTEST)

lint: ## Lint with ruff
	$(RUFF) check .

fmt: ## Auto-format with ruff
	$(RUFF) format .
	$(RUFF) check --fix .

types: ## Static type-check with mypy
	$(MYPY) agent tools utils api

eval: ## Run the mocked evaluation suite (no keys required)
	$(PY) -m evaluation.run --mocked

eval-live: ## Run the live evaluation against real APIs (needs keys)
	$(PY) -m evaluation.run --config configs/default.yaml

bench: ## Run the latency benchmark against the current code
	$(PY) -m benchmarks.latency_baseline

bench-fanout: ## Measure the geocoding parallelism speedup (no LLM tokens)
	rm -rf .cache; CACHE_ENABLED=false $(PY) -m benchmarks.geocode_fanout --workers 1 --trials 2
	rm -rf .cache; CACHE_ENABLED=false $(PY) -m benchmarks.geocode_fanout --workers 8 --trials 3

run: ## Run API (uvicorn) locally
	$(PY) -m uvicorn api.main:app --reload

up: ## Start the full stack with docker compose
	docker compose up --build

down: ## Stop the docker compose stack
	docker compose down

demo: ## Plan a sample trip offline using recorded fixtures (no keys)
	$(PY) scripts/demo_run.py
