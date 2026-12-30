"""Windows-safe FastAPI/uvicorn launcher for psycopg 3 AsyncPostgresSaver.

psycopg 3 async mode on Windows requires SelectorEventLoop rather than the
default ProactorEventLoop. On Linux/macOS it runs uvicorn directly.
"""

import asyncio
import selectors
import sys

import uvicorn


def main() -> None:
    config = uvicorn.Config(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        asyncio.run(
            server.serve(),
            loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
        )
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
