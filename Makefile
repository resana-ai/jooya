.PHONY: dev test lint compose-up compose-down migrate reference

dev:
	uv run python -m jooya_api

test:
	uv run pytest tests/unit tests/integration -v

lint:
	uv run ruff check .
	pnpm run lint

compose-up:
	docker compose up -d postgres valkey

compose-down:
	docker compose down

migrate:
	uv run alembic upgrade head

reference:
	uv run --frozen --all-packages python scripts/sync_reference.py
	uv run --frozen --all-packages python -m jooya_api.mcp.actions > docs/agent-actions.md
	pnpm --dir apps/web run reference
