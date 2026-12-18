# PR Sentinel developer commands. Run `make help` for the list.
SHELL := /bin/bash
COMPOSE := docker compose
BACKEND := cd backend &&
FRONTEND := cd frontend &&

.DEFAULT_GOAL := help
.PHONY: help env up down logs ps db dev-backend dev-frontend migrate test test-backend test-frontend test-scanners demo-secret demo-all eval lint fmt clean

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

env: ## Create .env from .env.example if missing
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example")

up: env ## Build and start db, backend and frontend (http://localhost:3000)
	$(COMPOSE) up --build -d
	@echo "Frontend: http://localhost:3000   API: http://localhost:8000/api/docs"

down: ## Stop the stack (data volume is kept)
	$(COMPOSE) down

logs: ## Follow logs of all services
	$(COMPOSE) logs -f --tail=100

ps: ## Show service status
	$(COMPOSE) ps

db: env ## Start only Postgres (localhost:5433)
	$(COMPOSE) up -d --wait db

dev-backend: db ## Run the backend on the host with reload (scanners will show as missing)
	$(BACKEND) uv run alembic upgrade head && uv run uvicorn app.main:app --reload --port 8000

dev-frontend: ## Run the frontend on the host with hot reload (expects backend on :8000)
	$(FRONTEND) pnpm dev

migrate: db ## Apply database migrations (host)
	$(BACKEND) uv run alembic upgrade head

test: test-backend test-frontend ## Run backend + frontend tests

test-backend: db ## Backend unit + integration tests (no scanners, no network)
	$(BACKEND) uv run pytest

test-frontend: ## Frontend unit tests
	$(FRONTEND) pnpm test

test-scanners: ## Scanner integration tests inside the backend container
	$(COMPOSE) run --rm --no-deps --entrypoint "" backend pytest -m scanners -p no:cacheprovider

eval: ## Evaluation harness: every labelled fixture, 3 modes, real pipeline -> eval-results/ + docs/evaluation.md
	mkdir -p eval-results
	$(COMPOSE) run --rm --entrypoint "" -v "$(CURDIR)/eval-results:/eval-results" backend python -m evaluation.run --out /eval-results
	python3 backend/evaluation/publish.py eval-results/latest.md docs/evaluation.md

demo-secret: ## Run the leaked-secret demo through the running API (needs `make up`)
	python3 scripts/demo.py $(if $(AI),--ai $(AI)) leaked-secret

demo-all: ## Run every demo scenario through the running API (needs `make up`; AI=never skips Gemini)
	python3 scripts/demo.py $(if $(AI),--ai $(AI))

lint: ## Ruff + mypy + eslint + tsc
	$(BACKEND) uv run ruff check . && uv run ruff format --check . && uv run mypy app evaluation
	$(FRONTEND) pnpm lint && pnpm typecheck

fmt: ## Auto-format backend code
	$(BACKEND) uv run ruff check --fix . && uv run ruff format .

clean: ## Stop the stack AND delete the database volume
	$(COMPOSE) down -v
