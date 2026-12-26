FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    chromium-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY . .

RUN pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev --extra all

ENV PATH="/app/.venv/bin:$PATH" \
    BROWSER_HEADLESS=true \
    BROWSER_NO_SANDBOX=true \
    MCP_TRANSPORT=sse \
    MCP_HOST=127.0.0.1 \
    MCP_PORT=8080

CMD ["browsermcp"]
