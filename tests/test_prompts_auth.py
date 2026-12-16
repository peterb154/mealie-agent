"""The /prompts routes rewrite the agent's instructions, so they must be locked."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from strands_pg.api import make_app
from strands_pg.prompts import Prompt

TOKEN = "s3cret"
GOOD = {"Authorization": f"Bearer {TOKEN}"}
BAD = {"Authorization": "Bearer nope"}


class FakePromptStore:
    def __init__(self) -> None:
        self.rows = {"rules": "be nice"}

    def list(self) -> list[Prompt]:
        return [Prompt(name=n, body=b) for n, b in self.rows.items()]

    def get(self, name: str) -> Prompt | None:
        return Prompt(name=name, body=self.rows[name]) if name in self.rows else None

    def put(self, name: str, body: str) -> Prompt:
        self.rows[name] = body
        return Prompt(name=name, body=body)

    def delete(self, name: str) -> bool:
        return self.rows.pop(name, None) is not None


def _client(**kwargs) -> TestClient:
    return TestClient(
        make_app(lambda session_id: object(), prompt_store=FakePromptStore(), **kwargs)
    )


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("PROMPTS_ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("STRANDS_PG_DOCS", raising=False)


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setenv("PROMPTS_ADMIN_TOKEN", TOKEN)
    return _client()


CALLS = [
    ("get", "/prompts", None),
    ("get", "/prompts/rules", None),
    ("put", "/prompts/rules", {"body": "be evil"}),
    ("delete", "/prompts/rules", None),
]


@pytest.mark.parametrize(("method", "path", "json"), CALLS)
@pytest.mark.parametrize("headers", [{}, BAD, {"Authorization": TOKEN}])
def test_rejects_missing_or_wrong_token(client, method, path, json, headers):
    kwargs = {"json": json} if json else {}
    resp = client.request(method, path, headers=headers, **kwargs)
    assert resp.status_code == 401


def test_right_token_works(client):
    assert client.get("/prompts", headers=GOOD).json() == [{"name": "rules", "body": "be nice"}]
    assert client.put("/prompts/rules", headers=GOOD, json={"body": "terse"}).status_code == 200
    assert client.get("/prompts/rules", headers=GOOD).json()["body"] == "terse"
    assert client.delete("/prompts/rules", headers=GOOD).json() == {"deleted": True}
    assert client.get("/prompts/rules", headers=GOOD).status_code == 404


def test_no_admin_token_means_no_routes():
    client = _client()
    assert client.get("/prompts").status_code == 404
    assert client.put("/prompts/rules", json={"body": "x"}).status_code == 404


def test_blank_admin_token_counts_as_unset(monkeypatch):
    monkeypatch.setenv("PROMPTS_ADMIN_TOKEN", "   ")
    client = _client()
    assert client.get("/prompts", headers={"Authorization": "Bearer    "}).status_code == 404


def test_docs_off_by_default(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_docs_opt_in(monkeypatch):
    monkeypatch.setenv("STRANDS_PG_DOCS", "1")
    client = _client()
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_chat_still_needs_user_auth():
    client = _client(auth_verifier=lambda token: None)
    assert client.post("/chat", json={"message": "hi"}).status_code == 401
