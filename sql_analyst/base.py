from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]
    truncated: bool = False

    def to_markdown(self) -> str:
        if not self.columns:
            return "Query returned 0 columns."
        if not self.rows:
            return f"Columns: {', '.join(self.columns)}\n\n(0 rows)"
        header = " | ".join(self.columns)
        sep = "-+-".join("-" * max(len(c), 3) for c in self.columns)
        lines = [header, sep]
        for row in self.rows:
            lines.append(" | ".join("" if v is None else str(v) for v in row))
        suffix = f"\n\n({len(self.rows)} rows" + (", truncated)" if self.truncated else ")")
        return "\n".join(lines) + suffix


class SQLBackend(ABC):
    """Abstract read-only SQL backend interface.

    Allows plugging in Postgres, SQL Server, or Oracle behind the same
    SQL Analyst MCP tools.
    """

    @abstractmethod
    def list_schemas(self) -> list[str]:
        """Return available schema names."""

    @abstractmethod
    def list_tables(self, schema: str = "public") -> list[dict[str, Any]]:
        """Return tables and views in the given schema."""

    @abstractmethod
    def describe_table(self, table: str, schema: str = "public") -> list[dict[str, Any]]:
        """Return column metadata for the given table."""

    @abstractmethod
    def profile_table(self, table: str, schema: str = "public", sample_limit: int = 1000) -> dict[str, Any]:
        """Return row count and per-column null/distinct profiling."""

    @abstractmethod
    def explain_query(self, sql: str) -> str:
        """Return the execution plan without modifying data."""

    @abstractmethod
    def run_query(self, sql: str, limit: int | None = None) -> QueryResult:
        """Execute a read-only query with row limit and timeout."""
