import os
import sqlite3
from pathlib import Path
from typing import Any
from contextlib import closing

try:
    import duckdb
    HAS_DUCKDB = True
except ImportError:
    HAS_DUCKDB = False


def _validate_db_path(path: str) -> Path:
    resolved = Path(path).expanduser().resolve()
    allowed = os.environ.get("ALLOWED_DB_PATH") or os.environ.get("ALLOWED_PATH")
    if allowed:
        base = Path(allowed).expanduser().resolve()
        try:
            resolved.relative_to(base)
        except ValueError:
            raise PermissionError(f"Access denied: '{resolved}' is outside allowed path '{base}'")
    return resolved


def _get_sqlite_conn(path: str) -> tuple[sqlite3.Connection, str]:
    resolved = _validate_db_path(path)
    uri = f"file:{resolved}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn, str(resolved)


def _get_duckdb_conn(path: str = ":memory:") -> Any:
    if not HAS_DUCKDB:
        raise ImportError("DuckDB not installed. Run: pip install duckdb")
    config = {"enable_external_access": False, "lock_configuration": True}
    if path == ":memory:":
        return duckdb.connect(":memory:", config=config)
    resolved = _validate_db_path(path)
    return duckdb.connect(str(resolved), read_only=True, config=config)


def _format_results(columns: list[str], rows: list[tuple]) -> str:
    if not rows:
        return "Query returned 0 rows"
    col_widths = [len(c) for c in columns]
    for row in rows:
        for i, val in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(val or "")))
    header = " | ".join(c.ljust(w) for c, w in zip(columns, col_widths))
    sep = "-+-".join("-" * w for w in col_widths)
    lines = [header, sep]
    for row in rows:
        lines.append(" | ".join(str(v or "").ljust(w) for v, w in zip(row, col_widths)))
    lines.append(f"\n({len(rows)} rows)")
    return "\n".join(lines)


async def query_sqlite(path: str, sql: str) -> str:
    try:
        if not sql.strip().upper().startswith(("SELECT", "PRAGMA", "WITH", "EXPLAIN")):
            return "SQLite error: Only read-only queries (SELECT, WITH, PRAGMA, EXPLAIN) are allowed."
        conn, resolved = _get_sqlite_conn(path)
        with closing(conn):
            cur = conn.execute(sql)
            columns = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall()
            result = _format_results(columns, [tuple(r) for r in rows])
            return f"Database: {resolved}\n\n{result}"
    except Exception as e:
        return f"SQLite error: {e}"


async def query_duckdb(path: str, sql: str) -> str:
    try:
        if not sql.strip().upper().startswith(("SELECT", "WITH", "EXPLAIN", "DESCRIBE", "SHOW")):
            return "DuckDB error: Only read-only queries (SELECT, WITH, EXPLAIN, DESCRIBE, SHOW) are allowed."
        conn = _get_duckdb_conn(path)
        with closing(conn):
            result = conn.execute(sql)
            columns = [d[0] for d in result.description] if result.description else []
            rows = result.fetchall()
            formatted = _format_results(columns, rows)
            db_name = path or ":memory:"
            return f"Database: {db_name}\n\n{formatted}"
    except Exception as e:
        return f"DuckDB error: {e}"


async def list_sqlite_tables(path: str) -> str:
    try:
        conn, resolved = _get_sqlite_conn(path)
        with closing(conn):
            cur = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            tables = [r[0] for r in cur.fetchall()]
            if not tables:
                return f"No tables found in {resolved}"
            lines = [f"# Tables — {resolved}", ""]
            for t in tables:
                safe_t = t.replace('"', '""')
                count = conn.execute(f"SELECT COUNT(*) FROM \"{safe_t}\"").fetchone()[0]
                lines.append(f"- {t} ({count} rows)")
            return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"


async def describe_sqlite_table(path: str, table: str) -> str:
    try:
        conn, resolved = _get_sqlite_conn(path)
        with closing(conn):
            safe_table = table.replace('"', '""')
            cur = conn.execute(f"PRAGMA table_info(\"{safe_table}\")")
            cols = cur.fetchall()
            if not cols:
                return f"Table '{table}' not found"
            lines = [f"# {table} — {resolved}", ""]
            for c in cols:
                pk = "🔑" if c[5] else " "
                nn = " NOT NULL" if c[3] else ""
                default = f" DEFAULT {c[4]}" if c[4] is not None else ""
                lines.append(f"  {pk} {c[1]} ({c[2]}){nn}{default}")
            count = conn.execute(f"SELECT COUNT(*) FROM \"{safe_table}\"").fetchone()[0]
            lines.append(f"\n{count} rows total")
            return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"


async def list_duckdb_tables(path: str = ":memory:") -> str:
    if not HAS_DUCKDB:
        return "Error: DuckDB not installed"
    try:
        conn = _get_duckdb_conn(path)
        with closing(conn):
            result = conn.execute(
                "SELECT table_name, (SELECT count(*) FROM information_schema.columns WHERE table_name = t.table_name) as cols FROM information_schema.tables t WHERE table_schema = 'main'"
            )
            tables = result.fetchall()
            if not tables:
                return "No tables found"
            db_name = path or ":memory:"
            lines = [f"# Tables — {db_name}", ""]
            for t, cols in tables:
                lines.append(f"- {t} ({cols} columns)")
            return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"
