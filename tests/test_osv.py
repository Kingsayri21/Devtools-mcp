import httpx

from devtools_mcp.services.deps import Dependency
from devtools_mcp.services.osv import OSVClient


async def test_query_batch_maps_vulns_and_skips_unpinned():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        import json

        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"results": [{"vulns": [{"id": "GHSA-1"}]}, {}]})

    client = OSVClient(transport=httpx.MockTransport(handler))
    a = Dependency("PyPI", "jinja2", "==2.0", "2.0", "r.txt")
    b = Dependency("PyPI", "requests", "==2.31.0", "2.31.0", "r.txt")
    c = Dependency("PyPI", "flask", ">=2", None, "r.txt")
    out = await client.query_batch([a, b, c])
    assert out == {a: ["GHSA-1"]}
    assert len(seen["body"]["queries"]) == 2  # unpinned excluded
