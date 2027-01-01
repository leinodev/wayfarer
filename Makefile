.PHONY: db-up db-down install dev-api dev-web dev-hosted dev-site worker migrate module-drop revision test test-api test-web e2e lint types seed \
	ci ci-backend ci-frontend ci-e2e ci-e2e-hosted ci-e2e-billing ci-site ci-pwa ci-images ci-smoke ci-restore audit

db-up:
	docker compose up -d --wait db storage
	# Browsers upload straight to storage: allow the dev server, the E2E web server and dev-hosted.
	cd backend && CORS_ORIGINS=http://localhost:5173,http://localhost:5199,http://localhost:5180 uv run python -m scripts.init_storage

db-down:
	docker compose down

install:
	cd backend && uv sync
	cd frontend && pnpm install

dev-api:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && pnpm dev

# The hosted service to click through by hand: billing on against a local fake Stripe, closed
# beta (prints an invite code), feedback link. Own ports (app on :5180), same dev database.
dev-hosted:
	scripts/dev-hosted.sh

# The landing page (site/) with hot reload on :4175; its links go to APP_URL (dev-hosted's app).
APP_URL ?= http://localhost:5180
dev-site:
	cd frontend && VITE_APP_URL=$(APP_URL) pnpm exec vite --config vite.site.config.ts --port 4175 --strictPort

# Background jobs (scheduler + queue); production runs it as its own container.
worker:
	cd backend && uv run python -m app.jobs worker

migrate:
	cd backend && uv run alembic upgrade head && uv run python -m app.core.modules migrate

# Drops one module's tables (its data is gone). Usage: make module-drop id=finances
module-drop:
	cd backend && uv run python -m app.core.modules downgrade $(id)

revision:
	cd backend && uv run alembic revision --autogenerate -m "$(m)"

test: test-api test-web

test-api:
	cd backend && uv run pytest --cov=app --cov-report=term-missing

test-web:
	cd frontend && pnpm test

# Needs Postgres up and migrated; starts (or reuses) the API and Vite dev servers.
e2e:
	cd frontend && pnpm e2e

lint:
	cd backend && uv run ruff check --no-cache . && uv run ruff format --no-cache --check . && uv run mypy
	cd frontend && pnpm lint && pnpm typecheck

types:
	cd frontend && pnpm types

seed:
	cd backend && uv run python -m scripts.seed_demo

# --- CI: the host-neutral contract (.github/workflows/ci.yml runs these targets) ---
E2E_ENV = E2E_API_PORT=8765 E2E_WEB_PORT=5199 E2E_OIDC_PORT=8766 FINANCES_FX_PROVIDER=off

ci: ci-backend ci-frontend ci-e2e ci-e2e-hosted ci-site ci-pwa ci-images ci-smoke ci-restore

# Needs Postgres (make db-up). Migrations must leave no drift; module migrations apply too.
ci-backend:
	cd backend && uv sync --frozen
	cd backend && uv run ruff check --no-cache . && uv run ruff format --no-cache --check . && uv run mypy
	cd backend && uv run alembic upgrade head && uv run alembic check
	cd backend && MODULES=finances,travelling uv run python -m app.core.modules migrate
	cd backend && uv run pytest --cov=app --cov-report=term-missing:skip-covered

# The generated API types must match the backend (fails if `make types` would change them).
ci-frontend:
	cd frontend && pnpm install --frozen-lockfile
	cd frontend && pnpm lint && pnpm typecheck
	cd frontend && pnpm types && git diff --exit-code -- src/api/schema.d.ts src/api/openapi.json
	cd frontend && pnpm test:coverage

# Both module setups: core only, and every module on.
ci-e2e:
	cd frontend && $(E2E_ENV) MODULES= E2E_MODULES= pnpm exec playwright test
	cd frontend && $(E2E_ENV) MODULES=finances,travelling E2E_MODULES=finances,travelling pnpm exec playwright test

# The hosted service: billing on (BILLING=stripe) against a local fake Stripe (trial to paid,
# failed payment, portal cancellation, Free limit, founder purchase and sold out) and the closed
# beta (invite codes, feedback link). The suite above stays self-hosted: billing off, open sign-up.
ci-e2e-hosted:
	cd frontend && pnpm exec playwright test -c playwright.hosted.config.ts

ci-e2e-billing: ci-e2e-hosted

# The landing page (site/), built and served by `vite preview`: content, links, a11y, globe.
ci-site:
	cd frontend && pnpm exec playwright test -c playwright.site.config.ts

# Known vulnerabilities in dependencies. Sends the dependency lists to PyPI's and npm's
# advisory services, so it is a manual step (docs/launch-checklist.md), not part of `ci`.
audit:
	cd backend && uv export --frozen --no-hashes --format requirements-txt > /tmp/wayfarer-requirements.txt
	uvx pip-audit --strict -r /tmp/wayfarer-requirements.txt
	cd frontend && pnpm audit --prod

# Production build behind `vite preview`: manifest, icons, service worker, offline shell.
ci-pwa:
	cd frontend && pnpm exec playwright test -c playwright.pwa.config.ts

ci-images:
	docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.smoke build

# Production compose on https://localhost:8443: health, register, goal, headers, client IPs.
ci-smoke:
	deploy/smoke.sh

# Seed -> encrypted backup -> restore into an empty database -> identical row counts.
ci-restore:
	deploy/backup/restore-check.sh

