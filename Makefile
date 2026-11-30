.PHONY: setup check test escape

setup:
	uv sync --locked

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

test:
	uv run pytest --ignore=tests/test_sandbox_escape.py --ignore=tests/test_e2e_mock.py

escape:  ## needs Docker; set AHL_RUNTIME=runsc to test under gVisor
	uv run pytest tests/test_sandbox_escape.py -v

e2e:  ## needs Docker and the mini-swe-agent image (see tests/test_e2e_mock.py)
	uv run pytest tests/test_e2e_mock.py -v
