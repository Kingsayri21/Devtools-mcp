"""Structural guarantee: no tool can be registered without the `guarded` choke point."""

import sqlite3

import pytest

from devtools_mcp.config import Settings
from devtools_mcp.rag.index import DocsIndex
from devtools_mcp.server import build_server
from devtools_mcp.services.database import ReadOnlyDatabase
from devtools_mcp.services.github import GitHubClient
from devtools_mcp.services.osv import OSVClient
from devtools_mcp.services.workspace import Workspace
from devtools_mcp.tools.code import make_code_tools
from devtools_mcp.tools.db import make_db_tools
from devtools_mcp.tools.deps import make_deps_tools
from devtools_mcp.tools.docs import make_docs_tools
from devtools_mcp.tools.github import make_github_tools
from devtools_mcp.tools.tests import make_test_tools

KNOWN_SCOPES = {
    "repo:read",
    "code:search",
    "code:read",
    "deps:read",
    "docs:read",
    "db:query",
    "tests:run",
}
EXPECTED_TOOLS = {
    "get_repo_summary",
    "list_open_pull_requests",
    "search_code",
    "read_file",
    "analyze_dependencies",
    "check_vulnerabilities",
    "search_docs",
    "read_doc",
    "docs_index",
    "list_tables",
    "describe_table",
    "query_database",
    "run_tests",
}


def _db(tmp_path):
    path = tmp_path / "t.db"
    sqlite3.connect(path).close()
    return path


def _factories(tmp_path):
    ws = Workspace(tmp_path)
    groups = [
        make_github_tools(GitHubClient()),
        make_code_tools(ws),
        make_deps_tools(ws, OSVClient()),
        make_docs_tools(DocsIndex(tmp_path)),
        make_db_tools(ReadOnlyDatabase(_db(tmp_path))),
        make_test_tools(ws, image="python:3.12-slim", timeout_seconds=1),
    ]
    return {name: fn for group in groups for name, fn in group.items()}


def test_every_factory_tool_is_guarded_with_a_known_scope(tmp_path):
    for name, fn in _factories(tmp_path).items():
        scope = getattr(fn, "guard_scope", None)
        assert scope in KNOWN_SCOPES, f"{name} is unguarded or uses an unknown scope"


def test_tool_inventory_matches_documentation(tmp_path):
    assert set(_factories(tmp_path)) == EXPECTED_TOOLS


def test_server_registers_only_guarded_tools(tmp_path):
    settings = Settings(
        workspace_root=tmp_path,
        docs_dir=tmp_path,
        database_path=_db(tmp_path),
        enable_test_runner=True,
    )
    server = build_server(settings)
    try:
        registered = server._tool_manager.list_tools()  # noqa: SLF001
    except AttributeError:
        pytest.skip("this mcp version does not expose the tool manager")
    assert {t.name for t in registered} == EXPECTED_TOOLS - {"docs_index"}
    for tool in registered:
        assert getattr(tool.fn, "guard_scope", None) in KNOWN_SCOPES, tool.name
