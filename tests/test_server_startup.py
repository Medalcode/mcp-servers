import importlib
import pytest

from servers.server_base import run_server

CORE_SERVERS = [
    "servers.memory",
    "servers.database_mcp",
    "servers.email_mcp",
    "servers.task_tracker",
    "servers.github_mcp",
    "servers.sql_analyst",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("module_name", CORE_SERVERS)
async def test_server_imports_and_lists_tools(module_name):
    mod = importlib.import_module(module_name)
    assert hasattr(mod, "mcp"), f"{module_name} missing FastMCP instance 'mcp'"
    tools = await mod.mcp.list_tools()
    assert len(tools) > 0, f"{module_name} exposes no tools"


def test_server_base_refuses_non_loopback_without_token(monkeypatch):
    mod = importlib.import_module("servers.memory")
    monkeypatch.setenv("MCP_TRANSPORT", "sse")
    monkeypatch.setenv("MCP_HOST", "0.0.0.0")
    monkeypatch.delenv("MCP_AUTH_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="MCP_AUTH_TOKEN"):
        run_server(mod.mcp, use_sse=True)
