import json

from mcp.server.fastmcp import FastMCP

from servers.server_base import run_server
from sql_analyst.base import SQLBackend
from sql_analyst.glossary import search_glossary
from sql_analyst.postgres import PostgresBackend

mcp = FastMCP("SQLAnalyst")

_backend: SQLBackend | None = None


def get_backend() -> SQLBackend:
    global _backend
    if _backend is None:
        _backend = PostgresBackend()
    return _backend


@mcp.tool()
def list_schemas() -> str:
    """List non-system schemas available in the connected read-only database."""
    schemas = get_backend().list_schemas()
    return "\n".join(schemas) if schemas else "No schemas found."


@mcp.tool()
def list_tables(schema: str = "public") -> str:
    """List tables and views in the specified database schema."""
    tables = get_backend().list_tables(schema=schema)
    if not tables:
        return f"No tables found in schema '{schema}'."
    return "\n".join(f"- {t['name']} ({t['type']})" for t in tables)


@mcp.tool()
def describe_table(table: str, schema: str = "public") -> str:
    """Show column names, data types, nullability, and defaults for a table."""
    cols = get_backend().describe_table(table=table, schema=schema)
    if not cols:
        return f"Table '{schema}.{table}' not found."
    lines = [f"# {schema}.{table}", ""]
    for c in cols:
        nn = " NOT NULL" if not c["nullable"] else ""
        default = f" DEFAULT {c['default']}" if c["default"] is not None else ""
        lines.append(f"- {c['column']} ({c['type']}){nn}{default}")
    return "\n".join(lines)


@mcp.tool()
def profile_table(table: str, schema: str = "public", sample_limit: int = 1000) -> str:
    """Profile a table with total row count plus null and distinct counts over a sample."""
    profile = get_backend().profile_table(table=table, schema=schema, sample_limit=sample_limit)
    return json.dumps(profile, indent=2, ensure_ascii=False)


@mcp.tool()
def explain_query(sql: str) -> str:
    """Return the database execution plan (EXPLAIN) for a SQL query without modifying data."""
    return get_backend().explain_query(sql)


@mcp.tool()
def run_query(sql: str, limit: int = 100) -> str:
    """Execute a read-only SQL query with configurable row limit and timeout."""
    result = get_backend().run_query(sql, limit=limit)
    return result.to_markdown()


@mcp.tool()
def lookup_glossary(term: str = "") -> str:
    """Search business glossary terms, definitions, formulas, and synonyms from YAML."""
    matches = search_glossary(term)
    if not matches:
        return f"No glossary terms matched '{term}'."
    return json.dumps(matches, indent=2, ensure_ascii=False)


def main() -> None:
    run_server(mcp, use_sse=True)


if __name__ == "__main__":
    main()
