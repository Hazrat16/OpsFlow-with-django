# OpsFlow developer commands. `make` alone lists them.
#
#   make setup   once: env files, Python and Node dependencies
#   make dev     everything for development, in one terminal

SHELL := bash
.DEFAULT_GOAL := help
.PHONY: help setup dev infra down migrate test lint e2e schema stack stack-down

help: ## List the commands
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-11s %s\n", $$1, $$2}'

setup: ## Once: copy env templates (never overwrites), install dependencies
	@test -f .env || { cp .env.example .env && echo "created .env"; }
	@test -f backend/.env || { cp backend/.env.example backend/.env && echo "created backend/.env"; }
	cd backend && uv sync
	cd frontend && npm install

dev: infra migrate frontend/node_modules ## Run Django, Celery worker + beat and Next.js (Ctrl-C stops all)
	@./scripts/dev.sh

infra: ## Start Postgres and Redis (Docker)
	@test -f .env && test -f backend/.env || { echo "Missing .env files: run 'make setup' first"; exit 1; }
	docker compose up -d --wait db redis

down: ## Stop Postgres and Redis (data is kept)
	docker compose down

migrate: ## Apply database migrations
	cd backend && uv run python manage.py migrate

# Reinstall Node packages only when the lockfile changed.
frontend/node_modules: frontend/package-lock.json
	cd frontend && npm install
	@touch $@

test: ## Backend tests and frontend unit tests (Postgres and Redis must be up)
	cd backend && uv run pytest -n auto
	cd frontend && npm test

lint: ## ruff, ESLint and TypeScript
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint && npm run typecheck

e2e: ## Browser tests (reuses `make dev` servers if they are running)
	cd frontend && npm run e2e

schema: ## Regenerate the frontend's API types after an API change
	cd frontend && npm run api:schema

stack: ## The production-like stack in containers, on http://localhost:8080
	docker compose --profile app up -d --build --wait

stack-down: ## Stop the container stack (Postgres and Redis too)
	docker compose --profile app down
