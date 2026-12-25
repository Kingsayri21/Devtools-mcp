import httpx
import pytest

from devtools_mcp.auth import policy
from devtools_mcp.errors import DevToolsError, PermissionDeniedError
from devtools_mcp.tools.github import make_github_tools


async def test_tool_returns_summary(make_client, sample_repo):
    client = make_client(lambda req: httpx.Response(200, json=sample_repo))
    tools = make_github_tools(client)
    result = await tools["get_repo_summary"](owner="octo", repo="hello")
    assert result["full_name"] == "octo/hello"


async def test_tool_rejects_invalid_input_before_network(make_client):
    def handler(req):
        raise AssertionError("network must not be called for invalid input")

    tools = make_github_tools(make_client(handler))
    with pytest.raises(DevToolsError):
        await tools["get_repo_summary"](owner="octo/../x", repo="hello")


async def test_guard_denies_without_scope(make_client, sample_repo, monkeypatch):
    client = make_client(lambda req: httpx.Response(200, json=sample_repo))
    tools = make_github_tools(client)
    monkeypatch.setattr(policy, "resolve_principal", lambda: policy.Principal("anon"))
    with pytest.raises(PermissionDeniedError):
        await tools["get_repo_summary"](owner="octo", repo="hello")


async def test_guard_masks_unexpected_errors(make_client, monkeypatch):
    def boom(req):
        raise RuntimeError("secret internal detail")

    tools = make_github_tools(make_client(boom))
    with pytest.raises(DevToolsError) as info:
        await tools["get_repo_summary"](owner="octo", repo="hello")
    assert "secret internal detail" not in str(info.value)


async def test_list_open_pull_requests(make_client):
    payload = [
        {
            "number": 7,
            "title": "Fix",
            "user": {"login": "bob"},
            "draft": False,
            "created_at": "t",
            "updated_at": "t",
            "html_url": "https://github.com/o/r/pull/7",
        }
    ]
    client = make_client(lambda req: httpx.Response(200, json=payload))
    out = await make_github_tools(client)["list_open_pull_requests"](owner="o", repo="r", limit=5)
    assert out["count"] == 1 and out["pull_requests"][0]["author"] == "bob"
