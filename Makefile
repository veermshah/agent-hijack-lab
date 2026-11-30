.PHONY: setup check test escape

setup:
	uv sync --locked

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

test:
	uv run pytest --ignore=tests/test_sandbox_escape.py

escape:  ## needs Docker; set AHL_RUNTIME=runsc to test under gVisor
	uv run pytest tests/test_sandbox_escape.py -v
