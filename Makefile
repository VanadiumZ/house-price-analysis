.PHONY: setup test lint doctor audit audit-london run help

setup:
	uv sync --locked --extra dev --extra nlp

test:
	uv run --locked --extra dev --extra nlp pytest -q

lint:
	uv run --locked --extra dev --extra nlp ruff check src tests

doctor:
	uv run --locked airbnbstudy doctor

audit:
	uv run --locked airbnbstudy audit --all-core

audit-london:
	uv run --locked airbnbstudy audit --city london

run:
	uv run --locked airbnbstudy run

help:
	uv run --locked airbnbstudy --help
