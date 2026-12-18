"""The HTTP surface is /mcp/ and /api/health. Everything else must 404.

Issue #30: the chat UI, shim and /openapi.json used to answer the internet.
"""

import pytest
from fastapi.testclient import TestClient
from fastmcp import FastMCP

from app import build_app


@pytest.fixture(scope="module")
def client():
    with TestClient(build_app(FastMCP("t"))) as c:
        yield c


def test_health_reports_commit(client, monkeypatch):
    monkeypatch.setenv("GIT_SHA", "abc1234")
    assert client.get("/api/health").json() == {"status": "ok", "commit": "abc1234"}


def test_mcp_is_mounted(client):
    r = client.post(
        "/mcp/",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "1"},
            },
        },
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert r.status_code == 200


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/"),
        ("get", "/static/shim.js"),
        ("get", "/static/app.js"),
        ("post", "/chat"),
        ("post", "/chat/stream"),
        ("get", "/chat/history"),
        ("post", "/chat/reset"),
        ("get", "/prompts"),
        ("get", "/docs"),
        ("get", "/redoc"),
        ("get", "/openapi.json"),
    ],
)
def test_retired_routes_are_gone(client, method, path):
    assert getattr(client, method)(path).status_code == 404
