import os
import sys
import logging

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP


def run_server(mcp: FastMCP, *, use_sse: bool = False, setup_logging: bool = False, env_path: str | None = None) -> None:
    if setup_logging:
        logging.basicConfig(
            stream=sys.stderr,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%H:%M:%S",
        )

    if env_path is None:
        env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    load_dotenv(env_path)

    if use_sse:
        transport = os.environ.get("MCP_TRANSPORT", "stdio")
        if transport == "sse":
            mcp.settings.host = os.environ.get("MCP_HOST", "0.0.0.0")
            mcp.settings.port = int(os.environ.get("MCP_PORT", "8080"))
            mcp.run(transport="sse")
            return

    mcp.run(transport="stdio")
