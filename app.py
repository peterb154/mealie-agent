"""mealie-agent — the Mealie MCP server behind the gateway's `mealie` mount.

Serves two things: the FastMCP app at ``/mcp/`` (see mcp_server.py) and
``/api/health``. There is no chat UI or chat API any more (issue #30), so
the app is a plain FastAPI rather than strands_pg's ``make_app``, which
always registers ``/chat*``.
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI
from fastmcp import FastMCP

from mcp_server import build_mcp

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def build_app(mcp: FastMCP) -> FastAPI:
    """The whole HTTP surface: /mcp/ and /api/health, nothing else."""
    mcp_app = mcp.http_app(path="/")
    app = FastAPI(
        title="mealie-agent",
        # The streamable-http session manager only starts inside the parent
        # app's lifespan.
        lifespan=mcp_app.lifespan,
        # Nothing here is for browsing: no /docs, /redoc or /openapi.json.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        # GIT_SHA is baked in at build time (deploy/autodeploy.sh passes it
        # as a build-arg), so this tells you which commit is live.
        return {"status": "ok", "commit": os.environ.get("GIT_SHA", "dev")}

    app.mount("/mcp", mcp_app)
    return app


_mcp = build_mcp()
if _mcp is None:
    # MCP is the only thing this app does. Without it, /api/health would
    # still say ok while the gateway got 404s, so refuse to start instead.
    raise RuntimeError("set MCP_SHARED_SECRET (or MEALIE_API_TOKEN for local dev)")

app = build_app(_mcp)
