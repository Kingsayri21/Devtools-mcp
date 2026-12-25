import sqlite3

import pytest

from devtools_mcp.errors import InvalidInputError, NotFoundError
from devtools_mcp.services.database import ReadOnlyDatabase


def make_db(tmp_path, rows=5):
    path = tmp_path / "app.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
    conn.executemany("INSERT INTO users(name) VALUES (?)", [(f"u{i}",) for i in range(rows)])
    conn.commit()
    conn.close()
    return path


async def test_select_works_and_truncates(tmp_path):
    db = ReadOnlyDatabase(make_db(tmp_path, rows=10), max_rows=3)
    res = await db.query("SELECT id, name FROM users ORDER BY id")
    assert res["columns"] == ["id", "name"] and res["row_count"] == 3 and res["truncated"] is True


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO users(name) VALUES ('x')",
        "UPDATE users SET name='x'",
        "DELETE FROM users",
        "DROP TABLE users",
        "CREATE TABLE t(x)",
        "PRAGMA writable_schema=ON",
        "ATTACH DATABASE ':memory:' AS m",
        "SELECT 1; DROP TABLE users",
        "",
    ],
)
async def test_everything_but_select_is_rejected(tmp_path, sql):
    db = ReadOnlyDatabase(make_db(tmp_path))
    with pytest.raises(InvalidInputError):
        await db.query(sql)
    assert (await db.query("SELECT count(*) FROM users"))["rows"] == [[5]]


async def test_runaway_query_times_out(tmp_path):
    db = ReadOnlyDatabase(make_db(tmp_path), timeout_seconds=0.3)
    with pytest.raises(InvalidInputError) as info:
        await db.query(
            "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT count(*) FROM c"
        )
    assert "time limit" in str(info.value)


async def test_schema_helpers(tmp_path):
    db = ReadOnlyDatabase(make_db(tmp_path))
    assert [r[0] for r in (await db.list_tables())["rows"]] == ["users"]
    assert "CREATE TABLE users" in (await db.describe_table("users"))["create_sql"]
    with pytest.raises(InvalidInputError):
        await db.describe_table("users; DROP TABLE users")
    with pytest.raises(NotFoundError):
        await db.describe_table("missing")
