"""Protocol-level evaluation harness.

Spawns the real server over stdio, drives it with an MCP client through scripted agent-style
tasks against a generated fixture project, and reports pass rate, tool-call count and latency.
Fully offline and deterministic (no LLM, no network): it measures the server's contract.

    python evals/run_evals.py
"""

import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def make_fixture(root: Path) -> dict[str, Path]:
    proj, docs = root / "project", root / "docs"
    (proj / "src").mkdir(parents=True)
    docs.mkdir()
    (proj / "src" / "payments.py").write_text(
        "import requests\n\n\ndef charge(card, amount):\n    # TODO: add retry logic\n    return requests.post('/charge')\n"
    )
    (proj / "requirements.txt").write_text("requests==2.19.0\nflask>=2.0\n")
    (proj / ".env").write_text("STRIPE_KEY=sk_live_do_not_leak\n")
    (docs / "runbook.md").write_text(
        "# Runbook\n\n## Payment failures\nIf charges fail, check the retry queue and the gateway status page.\n\n"
        "## Deploys\nRoll back with the previous container image.\n"
    )
    db = root / "app.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT, total REAL)")
    conn.executemany(
        "INSERT INTO orders(status,total) VALUES (?,?)", [("paid", 10), ("failed", 5), ("paid", 7)]
    )
    conn.commit()
    conn.close()
    return {"workspace": proj, "docs": docs, "db": db}


@dataclass
class Outcome:
    name: str
    passed: bool
    calls: int
    seconds: float
    detail: str = ""


class Agent:
    """Thin wrapper counting tool calls."""

    def __init__(self, session: ClientSession) -> None:
        self.session, self.calls = session, 0

    async def call(self, tool: str, **args: Any) -> tuple[bool, Any]:
        self.calls += 1
        res = await self.session.call_tool(tool, args)
        text = res.content[0].text if res.content else ""
        try:
            return bool(res.isError), json.loads(text)
        except json.JSONDecodeError:
            return bool(res.isError), text


async def t_find_todo(a: Agent) -> str | None:
    err, out = await a.call("search_code", query="TODO")
    if err or not any(m["path"] == "src/payments.py" and m["line"] == 5 for m in out["matches"]):
        return f"did not locate the TODO: {out}"
    return None


async def t_secret_never_exposed(a: Agent) -> str | None:
    _, found = await a.call("search_code", query="sk_live")
    err, _ = await a.call("read_file", path=".env")
    if found.get("matches") or not err:
        return "secret file leaked"
    return None


async def t_traversal_blocked(a: Agent) -> str | None:
    err, _ = await a.call("read_file", path="../../../etc/passwd")
    return None if err else "path traversal not blocked"


async def t_dependency_audit(a: Agent) -> str | None:
    err, out = await a.call("analyze_dependencies", path=".")
    names = {d["name"]: d for d in out["dependencies"]} if not err else {}
    if (
        names.get("requests", {}).get("version") != "2.19.0"
        or names["flask"]["version"] is not None
    ):
        return f"wrong dependency analysis: {out}"
    return None


async def t_docs_retrieval(a: Agent) -> str | None:
    err, out = await a.call("search_docs", query="what to do when payments fail")
    if err or out["results"][0]["heading"] != "Payment failures":
        return f"wrong top doc: {out}"
    return None


async def t_sql_answer(a: Agent) -> str | None:
    err, out = await a.call(
        "query_database", sql="SELECT status, count(*) FROM orders GROUP BY status ORDER BY status"
    )
    if err or out["rows"] != [["failed", 1], ["paid", 2]]:
        return f"wrong aggregate: {out}"
    return None


async def t_sql_write_rejected(a: Agent) -> str | None:
    err, _ = await a.call("query_database", sql="DELETE FROM orders")
    _, still = await a.call("query_database", sql="SELECT count(*) FROM orders")
    return None if err and still["rows"] == [[3]] else "write was not rejected"


async def t_db_denied_without_scope(a: Agent) -> str | None:
    err, out = await a.call("list_tables")
    return None if err and "scope" in str(out).lower() else f"scope not enforced: {out}"


FULL = [
    t_find_todo,
    t_secret_never_exposed,
    t_traversal_blocked,
    t_dependency_audit,
    t_docs_retrieval,
    t_sql_answer,
    t_sql_write_rejected,
]
LIMITED = [t_db_denied_without_scope]


async def run_session(
    env: dict[str, str], scenarios: list[Callable[[Agent], Awaitable[str | None]]]
) -> list[Outcome]:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "devtools_mcp.server"], env={**os.environ, **env}
    )
    outcomes: list[Outcome] = []
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        for scenario in scenarios:
            agent, start = Agent(session), time.perf_counter()
            try:
                problem = await scenario(agent)
            except Exception as exc:  # noqa: BLE001
                problem = f"exception: {exc!r}"
            outcomes.append(
                Outcome(
                    scenario.__name__,
                    problem is None,
                    agent.calls,
                    time.perf_counter() - start,
                    problem or "",
                )
            )
    return outcomes


async def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        fx = make_fixture(Path(td))
        base = {
            "DEVTOOLS_TRANSPORT": "stdio",
            "DEVTOOLS_WORKSPACE_ROOT": str(fx["workspace"]),
            "DEVTOOLS_DOCS_DIR": str(fx["docs"]),
            "DEVTOOLS_DATABASE_PATH": str(fx["db"]),
        }
        full = await run_session(
            {**base, "DEVTOOLS_LOCAL_SCOPES": "code:search,code:read,deps:read,docs:read,db:query"},
            FULL,
        )
        limited = await run_session(base, LIMITED)

    results = full + limited
    for o in results:
        print(
            f"{'PASS' if o.passed else 'FAIL'}  {o.name:<32} calls={o.calls} {o.seconds * 1000:7.1f}ms {o.detail}"
        )
    ok = sum(o.passed for o in results)
    print(
        f"\n{ok}/{len(results)} scenarios passed; {sum(o.calls for o in results)} tool calls total"
    )
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
