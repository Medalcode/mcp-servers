import os
from contextlib import contextmanager
from typing import Any

from sql_analyst.base import QueryResult, SQLBackend


class PostgresBackend(SQLBackend):
    """Read-only PostgreSQL backend for SQL Analyst.

    Security model:
    - Credentials come exclusively from environment variables:
      ``SQL_ANALYST_DSN`` (or standard ``PGHOST``/``PGPORT``/``PGDATABASE``/
      ``PGUSER``/``PGPASSWORD``).
    - Every connection opens transactions with ``READ ONLY`` enforced by
      PostgreSQL itself (not just SQL text filtering) and sets
      ``statement_timeout``.
    - A dedicated read-only database role should still be used in production.
    """

    def __init__(
        self,
        dsn: str | None = None,
        max_rows: int | None = None,
        timeout_ms: int | None = None,
    ) -> None:
        self.dsn = dsn or os.environ.get("SQL_ANALYST_DSN", "")
        self.max_rows = max_rows or int(os.environ.get("SQL_ANALYST_MAX_ROWS", "100"))
        self.timeout_ms = timeout_ms or int(os.environ.get("SQL_ANALYST_TIMEOUT_MS", "5000"))

    def _connect(self):
        try:
            import psycopg
        except ImportError as exc:
            raise ImportError(
                "psycopg is required for PostgresBackend. Install with: pip install 'psycopg[binary]'"
            ) from exc
        if self.dsn:
            conn = psycopg.connect(self.dsn)
        else:
            conn = psycopg.connect(
                host=os.environ.get("PGHOST", "127.0.0.1"),
                port=int(os.environ.get("PGPORT", "5432")),
                dbname=os.environ.get("PGDATABASE", ""),
                user=os.environ.get("PGUSER", ""),
                password=os.environ.get("PGPASSWORD", ""),
            )
        return conn

    @contextmanager
    def _readonly_cursor(self):
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("SET LOCAL statement_timeout = %s", (self.timeout_ms,))
                yield cur
        finally:
            conn.rollback()
            conn.close()

    def list_schemas(self) -> list[str]:
        sql = """
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name NOT IN ('pg_catalog', 'information_schema')
              AND schema_name NOT LIKE 'pg_toast%'
            ORDER BY schema_name
        """
        with self._readonly_cursor() as cur:
            cur.execute(sql)
            return [row[0] for row in cur.fetchall()]

    def list_tables(self, schema: str = "public") -> list[dict[str, Any]]:
        sql = """
            SELECT table_name, table_type
            FROM information_schema.tables
            WHERE table_schema = %s
            ORDER BY table_name
        """
        with self._readonly_cursor() as cur:
            cur.execute(sql, (schema,))
            return [{"name": row[0], "type": row[1]} for row in cur.fetchall()]

    def describe_table(self, table: str, schema: str = "public") -> list[dict[str, Any]]:
        sql = """
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
        """
        with self._readonly_cursor() as cur:
            cur.execute(sql, (schema, table))
            return [
                {
                    "column": row[0],
                    "type": row[1],
                    "nullable": row[2] == "YES",
                    "default": row[3],
                }
                for row in cur.fetchall()
            ]

    def profile_table(self, table: str, schema: str = "public", sample_limit: int = 1000) -> dict[str, Any]:
        cols = self.describe_table(table, schema)
        if not cols:
            return {"schema": schema, "table": table, "error": "Table not found"}

        from psycopg import sql as psql

        fq = psql.Identifier(schema, table)
        limit = max(1, min(int(sample_limit), self.max_rows * 100))

        with self._readonly_cursor() as cur:
            cur.execute(psql.SQL("SELECT COUNT(*) FROM {}").format(fq))
            row_count = cur.fetchone()[0]

            profiles = []
            for col in cols:
                col_id = psql.Identifier(col["column"])
                q = psql.SQL(
                    "SELECT COUNT(*) - COUNT({c}) AS nulls, COUNT(DISTINCT {c}) AS distinct_vals "
                    "FROM (SELECT {c} FROM {t} LIMIT %s) sub"
                ).format(c=col_id, t=fq)
                cur.execute(q, (limit,))
                nulls, distinct_vals = cur.fetchone()
                profiles.append(
                    {
                        "column": col["column"],
                        "type": col["type"],
                        "nulls_in_sample": nulls,
                        "distinct_in_sample": distinct_vals,
                    }
                )
        return {
            "schema": schema,
            "table": table,
            "row_count": row_count,
            "sample_limit": limit,
            "columns": profiles,
        }

    def explain_query(self, sql: str) -> str:
        from psycopg import sql as psql

        with self._readonly_cursor() as cur:
            cur.execute(psql.SQL("EXPLAIN {}").format(psql.SQL(sql)))
            return "\n".join(row[0] for row in cur.fetchall())

    def run_query(self, sql: str, limit: int | None = None) -> QueryResult:
        requested = self.max_rows if limit is None else int(limit)
        effective_limit = max(1, min(requested, self.max_rows))
        with self._readonly_cursor() as cur:
            cur.execute(sql)
            columns = [desc[0] for desc in cur.description] if cur.description else []
            rows = cur.fetchmany(effective_limit + 1) if columns else []
            truncated = len(rows) > effective_limit
            return QueryResult(columns=columns, rows=rows[:effective_limit], truncated=truncated)
