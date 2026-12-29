import os
import pytest

from servers import sql_analyst as server
from sql_analyst.base import QueryResult, SQLBackend
from sql_analyst.glossary import search_glossary


class FakeBackend(SQLBackend):
    def list_schemas(self):
        return ["public", "analytics"]

    def list_tables(self, schema="public"):
        return [{"name": "subscribers", "type": "BASE TABLE"}]

    def describe_table(self, table, schema="public"):
        return [{"column": "id", "type": "integer", "nullable": False, "default": None}]

    def profile_table(self, table, schema="public", sample_limit=1000):
        return {"schema": schema, "table": table, "row_count": 10, "columns": []}

    def explain_query(self, sql):
        return f"Seq Scan on demo -- {sql}"

    def run_query(self, sql, limit=None):
        return QueryResult(columns=["id", "name"], rows=[(1, "alice")], truncated=False)


def test_sql_analyst_tools_with_mock_backend(monkeypatch):
    monkeypatch.setattr(server, "_backend", FakeBackend())
    assert "analytics" in server.list_schemas()
    assert "subscribers" in server.list_tables("public")
    assert "id (integer) NOT NULL" in server.describe_table("subscribers", "public")
    assert '"row_count": 10' in server.profile_table("subscribers")
    assert "Seq Scan" in server.explain_query("SELECT 1")
    out = server.run_query("SELECT id, name FROM subscribers", limit=10)
    assert "alice" in out
    assert "(1 rows)" in out


@pytest.mark.asyncio
async def test_all_sql_analyst_tools_have_docstrings():
    tools = await server.mcp.list_tools()
    assert len(tools) == 7
    for t in tools:
        assert t.description and t.description.strip(), f"Tool {t.name} missing docstring"


def test_glossary_lookup():
    hits = search_glossary("ARPU")
    assert len(hits) == 1
    assert hits[0]["name"] == "ARPU"
    assert search_glossary("bajas")[0]["name"] == "Churn"


@pytest.mark.skipif(not os.environ.get("SQL_ANALYST_DSN"), reason="SQL_ANALYST_DSN not set")
def test_postgres_integration_readonly():
    from sql_analyst.postgres import PostgresBackend

    backend = PostgresBackend()
    res = backend.run_query("SELECT 1 AS ok")
    assert res.rows == [(1,)]


def test_postgres_run_query_clamps_negative_limit(monkeypatch):
    from contextlib import contextmanager
    from sql_analyst.postgres import PostgresBackend

    seen = {}

    class FakeCursor:
        description = [("id",)]

        def execute(self, sql, params=None):
            return None

        def fetchmany(self, n):
            seen["n"] = n
            return [(1,), (2,)]

    backend = PostgresBackend(max_rows=5)

    @contextmanager
    def fake_ro_cursor():
        yield FakeCursor()

    monkeypatch.setattr(backend, "_readonly_cursor", fake_ro_cursor)
    res = backend.run_query("SELECT id FROM demo", limit=-5)
    assert seen["n"] == 2
    assert res.rows == [(1,)]
    assert res.truncated is True


def test_glossary_handles_null_terms(tmp_path):
    glossary_file = tmp_path / "empty_terms.yaml"
    glossary_file.write_text("terms:\n", encoding="utf-8")
    assert search_glossary("ARPU", path=str(glossary_file)) == []


def test_glossary_handles_null_synonyms(tmp_path):
    glossary_file = tmp_path / "null_synonyms.yaml"
    glossary_file.write_text(
        "terms:\n  - name: ARPU\n    definition: Avg revenue\n    synonyms:\n",
        encoding="utf-8",
    )
    hits = search_glossary("revenue", path=str(glossary_file))
    assert len(hits) == 1
    assert hits[0]["name"] == "ARPU"
    assert search_glossary("zzz", path=str(glossary_file)) == []
