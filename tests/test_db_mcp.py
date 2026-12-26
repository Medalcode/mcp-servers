import pytest
import tempfile
import sqlite3
from db_mcp.engine import query_sqlite, list_sqlite_tables, describe_sqlite_table


@pytest.mark.asyncio
async def test_query_sqlite():
    tmp = tempfile.mktemp(suffix=".db")
    with sqlite3.connect(tmp) as conn:
        conn.execute("CREATE TABLE test (id INT, name TEXT)")
        conn.execute("INSERT INTO test VALUES (1, 'hello')")
        conn.commit()
    result = await query_sqlite(tmp, "SELECT * FROM test")
    assert "1" in result
    assert "hello" in result


@pytest.mark.asyncio
async def test_list_sqlite_tables():
    tmp = tempfile.mktemp(suffix=".db")
    with sqlite3.connect(tmp) as conn:
        conn.execute("CREATE TABLE foo (id INT)")
        conn.execute("CREATE TABLE bar (id INT)")
        conn.commit()
    result = await list_sqlite_tables(tmp)
    assert "foo" in result
    assert "bar" in result


@pytest.mark.asyncio
async def test_describe_sqlite_table():
    tmp = tempfile.mktemp(suffix=".db")
    with sqlite3.connect(tmp) as conn:
        conn.execute("CREATE TABLE t (id INT PRIMARY KEY, name TEXT NOT NULL)")
        conn.commit()
    result = await describe_sqlite_table(tmp, "t")
    assert "id" in result
    assert "name" in result
    assert "PRIMARY" in result or "\U0001f511" in result


@pytest.mark.asyncio
async def test_sqlite_rejects_write_query(tmp_path):
    db_file = tmp_path / "ro.db"
    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE t (id INT)")
        conn.commit()
    result = await query_sqlite(str(db_file), "DROP TABLE t")
    assert "Only read-only queries" in result


@pytest.mark.asyncio
async def test_sqlite_path_traversal_blocked(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "secret.db"
    with sqlite3.connect(outside) as conn:
        conn.execute("CREATE TABLE t (id INT)")
        conn.commit()
    monkeypatch.setenv("ALLOWED_DB_PATH", str(allowed))
    result = await query_sqlite(str(outside), "SELECT * FROM t")
    assert "Access denied" in result


@pytest.mark.asyncio
async def test_duckdb_blocks_copy_to_attach_and_read_csv(tmp_path):
    from db_mcp.engine import HAS_DUCKDB, query_duckdb

    if not HAS_DUCKDB:
        pytest.skip("duckdb not installed")

    target = tmp_path / "out.csv"
    res_copy = await query_duckdb(":memory:", f"COPY (SELECT 1 AS a) TO '{target}'")
    assert "Only read-only queries" in res_copy
    assert not target.exists()

    res_attach = await query_duckdb(":memory:", f"ATTACH '{tmp_path / 'x.db'}' AS x")
    assert "Only read-only queries" in res_attach

    target.write_text("a\n1\n", encoding="utf-8")
    res_csv = await query_duckdb(":memory:", f"SELECT * FROM read_csv('{target}')")
    assert "DuckDB error:" in res_csv
