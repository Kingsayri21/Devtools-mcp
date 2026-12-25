"""OSV (osv.dev) vulnerability lookup for pinned dependencies."""

import httpx

from devtools_mcp.errors import UpstreamError
from devtools_mcp.services.deps import Dependency


class OSVClient:
    def __init__(
        self,
        base_url: str = "https://api.osv.dev",
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def query_batch(self, deps: list[Dependency]) -> dict[Dependency, list[str]]:
        """Map each *pinned* dependency to its known vulnerability ids."""
        pinned = [d for d in deps if d.version]
        out: dict[Dependency, list[str]] = {}
        for i in range(0, len(pinned), 100):
            chunk = pinned[i : i + 100]
            body = {
                "queries": [
                    {"package": {"name": d.name, "ecosystem": d.ecosystem}, "version": d.version}
                    for d in chunk
                ]
            }
            try:
                resp = await self._client.post("/v1/querybatch", json=body)
                resp.raise_for_status()
                results = resp.json().get("results", [])
            except (httpx.HTTPError, ValueError) as exc:
                raise UpstreamError("Vulnerability database (OSV) is unavailable.") from exc
            for dep, res in zip(chunk, results, strict=False):
                ids = [v["id"] for v in (res or {}).get("vulns", []) if "id" in v]
                if ids:
                    out[dep] = ids
        return out
