.PHONY: reproduce test

reproduce:
	uv sync --frozen
	uv run alan-ces reproduce

test:
	uv sync --extra dev --frozen
	uv run pytest
	uv run ruff check src tests
