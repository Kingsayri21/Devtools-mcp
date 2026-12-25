.PHONY: install lint type test run
install:
	pip install -e ".[dev]"
lint:
	ruff check . && ruff format --check .
type:
	mypy
test:
	pytest -q
run:
	devtools-mcp
