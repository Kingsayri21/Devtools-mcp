import logging

import httpx

from devtools_mcp.tools.github import make_github_tools


async def test_guarded_tool_works_and_audits_with_logging_enabled(make_client, sample_repo, caplog):
    caplog.set_level(logging.INFO, logger="devtools.audit")
    client = make_client(lambda req: httpx.Response(200, json=sample_repo))
    tools = make_github_tools(client)
    result = await tools["get_repo_summary"](owner="octo", repo="hello")
    assert result["full_name"] == "octo/hello"
    record = next(r for r in caplog.records if r.name == "devtools.audit")
    assert record.tool == "get_repo_summary"
    assert record.outcome == "ok"
    assert record.tool_args == {"owner": "octo", "repo": "hello"}
