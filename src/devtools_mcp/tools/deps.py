"""Dependency analysis and vulnerability lookup."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from devtools_mcp.errors import InvalidInputError, NotFoundError
from devtools_mcp.guard import guarded
from devtools_mcp.services import deps as deps_service
from devtools_mcp.services.osv import OSVClient
from devtools_mcp.services.workspace import Workspace

Tool = Callable[..., Awaitable[dict[str, Any]]]


def make_deps_tools(ws: Workspace, osv: OSVClient) -> dict[str, Tool]:
    async def _load(path: str) -> list[deps_service.Dependency]:
        directory = ws.resolve(path)
        if not directory.is_dir():
            raise NotFoundError("Directory not found.")
        found = await asyncio.to_thread(deps_service.discover, directory, ws.root)
        if not found:
            raise InvalidInputError(
                "No supported manifest (requirements*.txt, pyproject.toml, package.json) found."
            )
        return found

    @guarded("analyze_dependencies", "deps:read")
    async def analyze_dependencies(path: str = ".") -> dict[str, Any]:
        """List declared dependencies from requirements*.txt, pyproject.toml and package.json
        in a workspace directory, noting which are pinned to an exact version.

        Args:
            path: Directory relative to the workspace root.
        """
        found = await _load(path)
        return {
            "total": len(found),
            "pinned": sum(1 for d in found if d.version),
            "unpinned": sum(1 for d in found if not d.version),
            "dependencies": [d.to_dict() for d in found],
        }

    @guarded("check_vulnerabilities", "deps:read")
    async def check_vulnerabilities(path: str = ".") -> dict[str, Any]:
        """Check pinned dependencies against the OSV vulnerability database. Unpinned
        dependencies cannot be checked precisely and are reported separately.

        Args:
            path: Directory relative to the workspace root.
        """
        found = await _load(path)
        hits = await osv.query_batch(found)
        return {
            "checked": sum(1 for d in found if d.version),
            "skipped_unpinned": [d.name for d in found if not d.version],
            "vulnerable": [
                {
                    "name": d.name,
                    "version": d.version,
                    "ecosystem": d.ecosystem,
                    "advisories": [
                        {"id": i, "url": f"https://osv.dev/vulnerability/{i}"} for i in ids
                    ],
                }
                for d, ids in hits.items()
            ],
        }

    return {
        "analyze_dependencies": analyze_dependencies,
        "check_vulnerabilities": check_vulnerabilities,
    }
