.PHONY: sync sync-dev preflight reproduce test lint

sync:
	uv sync --frozen

sync-dev:
	uv sync --extra dev --frozen

preflight:
	uv run alan-ces preflight

reproduce:
	uv run alan-ces reproduce

test: sync-dev
	uv run pytest

lint: sync-dev
	uv run ruff check src tests notebooks/reproduce_manuscript.ipynb
