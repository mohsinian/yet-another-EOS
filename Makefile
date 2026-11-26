COMPOSE := docker compose
APP_NOW ?= 2026-11-11T15:00:00Z

.PHONY: help up down logs ps reset test rules-report db-up api-dev api-test api-lint web-dev web-check gen-api

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-14s %s\n", $$1, $$2}'

# --- Whole stack (Docker) ----------------------------------------------------------

up: ## Build and start db, api, web and edge; open http://localhost:8080
	$(COMPOSE) up --build -d
	@echo "App: http://localhost:8080   API docs: http://localhost:8080/api/docs"

down: ## Stop the stack (data is kept; add -v by hand to wipe it)
	$(COMPOSE) down

logs: ## Follow logs from all containers
	$(COMPOSE) logs -f

ps: ## Show container status
	$(COMPOSE) ps

test: ## Run every suite in Docker: API (pytest), web (lint, types, unit), two-browser E2E
	./scripts/test.sh

reset: ## Reset the database to the seed state and restart the API (its clock restarts at APP_NOW)
	$(COMPOSE) run --rm -T api python -m app.seed --reset
	$(COMPOSE) restart api

rules-report: ## Print the rules report JSON for APP_NOW (make rules-report APP_NOW=2026-11-18T15:00:00Z)
	@$(COMPOSE) run --rm -T -e APP_NOW=$(APP_NOW) api python -m app.cli rules-report

# --- Local development (outside Docker; Postgres comes from the db container) ------

db-up: ## Start only Postgres (localhost:55432)
	$(COMPOSE) up -d db

api-dev: db-up ## Run the API with reload on http://localhost:8000
	cd api && uv run alembic upgrade head && uv run python -m app.seed && uv run uvicorn app.main:app --reload --port 8000

api-test: db-up ## Run the API test suite
	cd api && uv run pytest

api-lint: ## Lint and format-check the API
	cd api && uv run ruff check . && uv run ruff format --check .

web-dev: ## Run Next.js dev server on http://localhost:3000, proxying /api to the local API
	cd web && API_PROXY_URL=http://localhost:8000 npm run dev

web-check: ## Lint, type-check and build the web app
	cd web && npm run lint && npm run typecheck && npm run build

gen-api: ## Regenerate web/src/lib/api/schema.d.ts from api/openapi.json
	cd web && npm run gen:api
