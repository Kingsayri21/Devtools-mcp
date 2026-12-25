"""Read-only GitHub client. Pure service layer: no MCP imports, easy to unit test."""

import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field, field_validator

from devtools_mcp.errors import (
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
    UpstreamError,
)

logger = logging.getLogger(__name__)

# GitHub owner/repo naming rules, enforced strictly to prevent path injection into API URLs.
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")


class RepoRef(BaseModel):
    owner: str
    repo: str

    @field_validator("owner")
    @classmethod
    def _check_owner(cls, v: str) -> str:
        if not _OWNER_RE.fullmatch(v):
            raise ValueError("invalid GitHub owner name")
        return v

    @field_validator("repo")
    @classmethod
    def _check_repo(cls, v: str) -> str:
        if v in {".", ".."} or not _REPO_RE.fullmatch(v):
            raise ValueError("invalid GitHub repository name")
        return v


class RepoSummary(BaseModel):
    full_name: str
    description: str | None = None
    language: str | None = None
    stars: int = Field(ge=0)
    forks: int = Field(ge=0)
    open_issues: int = Field(ge=0)
    default_branch: str
    topics: list[str] = []
    license: str | None = None
    archived: bool = False
    pushed_at: str | None = None
    html_url: str


class PullRequestSummary(BaseModel):
    number: int
    title: str
    author: str | None = None
    draft: bool = False
    created_at: str | None = None
    updated_at: str | None = None
    html_url: str


class GitHubClient:
    def __init__(
        self,
        base_url: str = "https://api.github.com",
        token: str | None = None,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "devtools-mcp",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._client = httpx.AsyncClient(
            base_url=base_url, headers=headers, timeout=timeout, transport=transport
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            resp = await self._client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise UpstreamError("GitHub request timed out.") from exc
        except httpx.HTTPError as exc:
            raise UpstreamError("Could not reach GitHub.") from exc

        if resp.status_code == 404:
            raise NotFoundError("Repository not found (or not accessible with current token).")
        if resp.status_code == 401:
            raise PermissionDeniedError("GitHub rejected the configured credentials.")
        if resp.status_code in (403, 429):
            if resp.headers.get("x-ratelimit-remaining") == "0" or resp.status_code == 429:
                raise RateLimitedError()
            raise PermissionDeniedError("GitHub denied access to this resource.")
        if resp.status_code >= 400:
            logger.warning("github_error", extra={"status": resp.status_code, "path": path})
            raise UpstreamError()
        return resp.json()

    async def get_repo_summary(self, ref: RepoRef) -> RepoSummary:
        data = await self._get(f"/repos/{ref.owner}/{ref.repo}")
        license_info = data.get("license") or {}
        return RepoSummary(
            full_name=data["full_name"],
            description=data.get("description"),
            language=data.get("language"),
            stars=data.get("stargazers_count", 0),
            forks=data.get("forks_count", 0),
            open_issues=data.get("open_issues_count", 0),
            default_branch=data["default_branch"],
            topics=data.get("topics", []),
            license=license_info.get("spdx_id"),
            archived=data.get("archived", False),
            pushed_at=data.get("pushed_at"),
            html_url=data["html_url"],
        )

    async def list_open_pull_requests(
        self, ref: RepoRef, limit: int = 10
    ) -> list[PullRequestSummary]:
        limit = max(1, min(limit, 30))
        data = await self._get(
            f"/repos/{ref.owner}/{ref.repo}/pulls",
            {"state": "open", "per_page": limit, "sort": "updated", "direction": "desc"},
        )
        return [
            PullRequestSummary(
                number=pr["number"],
                title=pr["title"],
                author=(pr.get("user") or {}).get("login"),
                draft=pr.get("draft", False),
                created_at=pr.get("created_at"),
                updated_at=pr.get("updated_at"),
                html_url=pr["html_url"],
            )
            for pr in data
        ]
