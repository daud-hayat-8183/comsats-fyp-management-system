"""Windows-safe FastAPI Uvicorn runner enforcing SelectorEventLoop for Psycopg 3 async."""

from __future__ import annotations

import asyncio
import os
import sys

import uvicorn


def main() -> None:
    host = os.environ.get("API_HOST", "127.0.0.1")
    port = int(os.environ.get("API_PORT", "8000"))

    config = uvicorn.Config(
        "app.main:app",
        host=host,
        port=port,
        log_level="info",
        loop="asyncio",
    )
    server = uvicorn.Server(config)

    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
