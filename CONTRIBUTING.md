# Contributing

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]" pre-commit && pre-commit install
ruff format . && ruff check . && mypy && pytest -q && python evals/run_evals.py
```

Rules for new tools:
1. Wrap every tool with `@guarded("<name>", "<scope>")`. `tests/test_tool_coverage.py` fails otherwise.
2. Validate inputs (Pydantic / `Annotated[..., Field(...)]`) before touching I/O.
3. Keep services free of MCP imports; put logic there and keep handlers thin.
4. Add a security test (abuse case) next to the happy-path test, and a row in `docs/threat-model.md`.
5. Mark any returned third-party text as untrusted in the tool description.
