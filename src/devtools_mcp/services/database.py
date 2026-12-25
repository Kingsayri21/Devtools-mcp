"""Controlled, read-only SQL access (SQLite, stdlib only).

Defense in depth - any single layer failing still leaves the others:
  1. file opened with mode=ro and PRAGMA query_only=ON
  2. SQLite *authorizer* callback: only SELECT / READ / FUNCTION / RECURSIVE are allowed, so
     INSERT, DDL, PRAGMA, ATTACH, etc. are rejected by the engine itself (no regex parsing)
  3. one statement per call (sqlite3 enforces this)
  4. SQL length and value-size limits, row cap, wall-clock timeout via progress handler
"""

import asyncio
import re
import sqlite3
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from devtools_mcp.errors import InvalidInputError, NotFoundError

_RECURSIVE = getattr(sqlite3, "SQLITE_RECURSIVE", 33)
_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, _RECURSIVE}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _authorizer(action: int, *_: Any) -> int:
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


class ReadOnlyDatabase:
    def __init__(self, path: Path, *, max_rows: int = 200, timeout_seconds: float = 3.0) -> None:
        self.path = path.resolve()
        if not self.path.is_file():
            raise NotFoundError("Database file does not exist.")
        self.max_rows = max_rows
        self.timeout = timeout_seconds

    def _run(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any]:
        if not sql.strip():
            raise InvalidInputError("SQL must not be empty.")
        uri = f"file:{quote(str(self.path))}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=self.timeout)
        try:
            conn.execute("PRAGMA query_only = ON")
            conn.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 5_000)
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
            conn.set_authorizer(_authorizer)
            deadline = time.monotonic() + self.timeout
            conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
            cur = conn.execute(sql, params)
            columns = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchmany(self.max_rows + 1)
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if "interrupted" in msg:
                raise InvalidInputError("Query exceeded the time limit.") from exc
            raise InvalidInputError(f"Query rejected: {exc}") from exc
        except (sqlite3.DatabaseError, sqlite3.Warning, sqlite3.ProgrammingError) as exc:
            raise InvalidInputError(f"Query rejected: {exc}") from exc
        finally:
            conn.close()
        truncated = len(rows) > self.max_rows
        return {
            "columns": columns,
            "rows": [list(r) for r in rows[: self.max_rows]],
            "row_count": min(len(rows), self.max_rows),
            "truncated": truncated,
        }

    async def query(self, sql: str) -> dict[str, Any]:
        return await asyncio.to_thread(self._run, sql)

    async def list_tables(self) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._run,
            "SELECT name, type FROM sqlite_master "
            "WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name",
        )

    async def describe_table(self, name: str) -> dict[str, Any]:
        if not _IDENT.fullmatch(name):
            raise InvalidInputError("Invalid table name.")
        res = await asyncio.to_thread(
            self._run, "SELECT sql FROM sqlite_master WHERE name = ?", (name,)
        )
        if not res["rows"]:
            raise NotFoundError("Table not found.")
        return {"table": name, "create_sql": res["rows"][0][0]}
