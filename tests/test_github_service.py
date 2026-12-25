import httpx
import pytest
from pydantic import ValidationError

from devtools_mcp.errors import (
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
    UpstreamError,
)
from devtools_mcp.services.github import RepoRef


async def test_get_repo_summary_ok(make_client, sample_repo):
    client = make_client(lambda req: httpx.Response(200, json=sample_repo))
    summary = await client.get_repo_summary(RepoRef(owner="octo", repo="hello"))
    assert summary.full_name == "octo/hello"
    assert summary.stars == 12
    assert summary.license == "MIT"


@pytest.mark.parametrize(
    ("status", "headers", "exc"),
    [
        (404, {}, NotFoundError),
        (401, {}, PermissionDeniedError),
        (403, {"x-ratelimit-remaining": "0"}, RateLimitedError),
        (403, {}, PermissionDeniedError),
        (429, {}, RateLimitedError),
        (500, {}, UpstreamError),
    ],
)
async def test_error_mapping(make_client, status, headers, exc):
    client = make_client(lambda req: httpx.Response(status, headers=headers, json={}))
    with pytest.raises(exc):
        await client.get_repo_summary(RepoRef(owner="octo", repo="hello"))


async def test_timeout_maps_to_upstream_error(make_client):
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    client = make_client(handler)
    with pytest.raises(UpstreamError):
        await client.get_repo_summary(RepoRef(owner="octo", repo="hello"))


@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("octo/../admin", "hello"),
        ("octo", "../../etc/passwd"),
        ("octo", ".."),
        ("-bad", "hello"),
        ("octo", "he llo"),
        ("octo", "a" * 101),
        ("", "hello"),
    ],
)
def test_repo_ref_rejects_malicious_input(owner, repo):
    with pytest.raises(ValidationError):
        RepoRef(owner=owner, repo=repo)
