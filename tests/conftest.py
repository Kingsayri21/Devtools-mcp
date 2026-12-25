import httpx
import pytest

from devtools_mcp.services.github import GitHubClient

SAMPLE_REPO = {
    "full_name": "octo/hello",
    "description": "demo",
    "language": "Python",
    "stargazers_count": 12,
    "forks_count": 3,
    "open_issues_count": 1,
    "default_branch": "main",
    "topics": ["mcp"],
    "license": {"spdx_id": "MIT"},
    "archived": False,
    "pushed_at": "2026-01-01T00:00:00Z",
    "html_url": "https://github.com/octo/hello",
}


@pytest.fixture
def make_client():
    clients: list[GitHubClient] = []

    def _make(handler) -> GitHubClient:
        c = GitHubClient(transport=httpx.MockTransport(handler))
        clients.append(c)
        return c

    yield _make


@pytest.fixture
def sample_repo() -> dict:
    return dict(SAMPLE_REPO)
