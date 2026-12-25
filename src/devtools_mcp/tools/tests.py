"""Sandboxed test execution tool (disabled unless DEVTOOLS_ENABLE_TEST_RUNNER=true)."""

from collections.abc import Awaitable, Callable
from typing import Any

from devtools_mcp.errors import NotFoundError
from devtools_mcp.guard import guarded
from devtools_mcp.services import testrunner
from devtools_mcp.services.workspace import Workspace

Tool = Callable[..., Awaitable[dict[str, Any]]]


def make_test_tools(ws: Workspace, *, image: str, timeout_seconds: int) -> dict[str, Tool]:
    @guarded("run_tests", "tests:run")
    async def run_tests(path: str = ".", selector: str | None = None) -> dict[str, Any]:
        """Run pytest for a project directory inside an isolated, network-less container.

        Args:
            path: Project directory relative to the workspace root.
            selector: Optional pytest node id or path, e.g. "tests/test_api.py::test_ok".
        """
        directory = ws.resolve(path)
        if not directory.is_dir():
            raise NotFoundError("Directory not found.")
        return await testrunner.run_tests(
            source_dir=directory, image=image, timeout_seconds=timeout_seconds, selector=selector
        )

    return {"run_tests": run_tests}
