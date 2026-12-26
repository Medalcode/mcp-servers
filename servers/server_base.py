import os
import sys
import logging

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _is_loopback(host: str) -> bool:
    return host.strip().lower() in _LOOPBACK_HOSTS


def _wrap_bearer_auth(app, token: str):
    """ASGI middleware enforcing Authorization: Bearer <token>."""
    expected = f"Bearer {token}".encode("utf-8")

    async def middleware(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers", []))
            if headers.get(b"authorization", b"") != expected:
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send(
                    {
                        "type": "http.response.body",
                        "body": b'{"error":"Unauthorized"}',
                    }
                )
                return
        await app(scope, receive, send)

    return middleware


def run_server(
    mcp: FastMCP,
    *,
    use_sse: bool = False,
    setup_logging: bool = False,
    env_path: str | None = None,
) -> None:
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
            host = os.environ.get("MCP_HOST", "127.0.0.1")
            port = int(os.environ.get("MCP_PORT", "8080"))
            token = os.environ.get("MCP_AUTH_TOKEN", "").strip()

            if not _is_loopback(host) and not token:
                raise RuntimeError(
                    f"Refusing to bind SSE server to non-loopback host '{host}' "
                    "without MCP_AUTH_TOKEN set."
                )

            mcp.settings.host = host
            mcp.settings.port = port

            if token:
                import uvicorn

                app = _wrap_bearer_auth(mcp.sse_app(), token)
                uvicorn.run(app, host=host, port=port, log_level="warning")
                return

            mcp.run(transport="sse")
            return

    mcp.run(transport="stdio")
