"""MCP server entrypoint. stdio for local clients; streamable HTTP (JWT-protected) for remote."""

import logging
from typing import Any

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from devtools_mcp import __version__, prompts
from devtools_mcp.auth.jwt_verifier import TokenVerifier
from devtools_mcp.auth.middleware import SecurityMiddleware
from devtools_mcp.config import Settings, get_settings
from devtools_mcp.observability.logging import configure_logging
from devtools_mcp.observability.metrics import render_metrics
from devtools_mcp.rag.embeddings import make_embedder
from devtools_mcp.rag.index import DocsIndex
from devtools_mcp.security.ratelimit import TokenBucketLimiter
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

logger = logging.getLogger(__name__)

PUBLIC_PATHS = {"/healthz"}
PATH_SCOPES = {"/metrics": "metrics:read"}


def build_server(settings: Settings | None = None, github: GitHubClient | None = None) -> FastMCP:
    s = settings or get_settings()
    token = s.github_token.get_secret_value() if s.github_token else None
    github = github or GitHubClient(
        base_url=s.github_api_url, token=token, timeout=s.http_timeout_seconds
    )

    mcp = FastMCP(
        "devtools-mcp",
        host=s.host,
        port=s.port,
        stateless_http=s.stateless_http,
        json_response=True,
    )

    def register(tools: dict[str, Any]) -> None:
        for name, fn in tools.items():
            mcp.add_tool(fn, name=name)

    register(make_github_tools(github))

    ws: Workspace | None = None
    if s.workspace_root:
        ws = Workspace(s.workspace_root)
        register(make_code_tools(ws))
        register(make_deps_tools(ws, OSVClient(s.osv_api_url, s.http_timeout_seconds)))
        if s.enable_test_runner:
            register(
                make_test_tools(ws, image=s.test_image, timeout_seconds=s.test_timeout_seconds)
            )
    if s.docs_dir:
        embedder = make_embedder(s.embedder, s.embedding_model)
        docs = make_docs_tools(DocsIndex(s.docs_dir, embedder=embedder))
        register({k: v for k, v in docs.items() if k != "docs_index"})
        mcp.resource("docs://index", name="docs_index")(docs["docs_index"])
    if s.database_path:
        register(
            make_db_tools(
                ReadOnlyDatabase(
                    s.database_path, max_rows=s.db_max_rows, timeout_seconds=s.db_timeout_seconds
                )
            )
        )

    mcp.prompt(name="code_review")(prompts.code_review)
    mcp.prompt(name="dependency_audit")(prompts.dependency_audit)
    mcp.prompt(name="incident_triage")(prompts.incident_triage)

    @mcp.resource("devtools://about")
    def about() -> str:
        """Server name and version."""
        return f"devtools-mcp v{__version__}"

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> Response:
        return JSONResponse({"status": "ok", "version": __version__})

    @mcp.custom_route("/metrics", methods=["GET"])
    async def metrics(_: Request) -> Response:
        body, content_type = render_metrics()
        return Response(body, media_type=content_type)

    return mcp


def build_http_app(mcp: FastMCP, s: Settings) -> Any:
    """The streamable-HTTP ASGI app wrapped in the security middleware. Fails closed."""
    verifier = TokenVerifier.from_settings(s)  # raises if auth is not fully configured
    limiter = TokenBucketLimiter(s.rate_limit_per_minute / 60.0, s.rate_limit_burst)
    fail_limiter = TokenBucketLimiter(s.auth_fail_per_minute / 60.0, max(5, s.auth_fail_per_minute))
    return SecurityMiddleware(
        mcp.streamable_http_app(),
        verifier=verifier,
        limiter=limiter,
        fail_limiter=fail_limiter,
        public_paths=PUBLIC_PATHS,
        path_scopes=PATH_SCOPES,
        trusted_proxy_hops=s.trusted_proxy_hops,
    )


def main() -> None:
    s = get_settings()
    configure_logging(s.log_level)
    logger.info("starting", extra={"transport": s.transport, "version": __version__})
    mcp = build_server(s)
    if s.transport == "stdio":
        mcp.run(transport="stdio")
        return

    import uvicorn

    uvicorn.run(build_http_app(mcp, s), host=s.host, port=s.port, log_config=None)


if __name__ == "__main__":
    main()
