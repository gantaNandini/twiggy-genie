"""Local regression checks. Simulated provider replies never create a live report."""

import json
from collections import deque
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

import reporting
import store
from app import app
from guardrails import authorize
from live_groq import verify_cases
from security import RateWindow


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", str(tmp_path / "demo.db"))
    monkeypatch.setattr(app, "window", RateWindow())
    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setattr("planner._recent", deque())
    monkeypatch.setattr("planner._blocked_until", 0)
    store.init()
    c = TestClient(app)
    try:
        yield c
    finally:
        c.close()


def test_no_secret_echo(client):
    r = client.post(
        "/api/login", json={"password": "secret", "email": "test@example.org"}
    )
    assert (
        r.status_code == 422 and "secret" not in r.text and "example.org" not in r.text
    )
    assert "no-store" in r.headers["cache-control"]


def test_limit(client):
    for _ in range(12):
        assert client.post("/api/login", json={}).status_code == 422
    assert client.post("/api/login", json={}).status_code == 429
    authorize(client)
    assert client.get("/api/cart").status_code == 200


def test_window_recovers():
    window = RateWindow()
    with patch("security.time.monotonic", return_value=1):
        for _ in range(10):
            assert window.allow("/api/signup", "a")
        assert not window.allow("/api/signup", "a")
        assert window.allow("/api/signup", "b")
    assert window.allow("/api/signup", "a")


def test_headers(client):
    for path in ["/", "/evals"]:
        h = client.get(path).headers
        assert "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff"
    for path in ["/api/cart", "/mcp", "/api/eval/token"]:
        assert "no-store" in client.post(path, json={}).headers["cache-control"]


def test_body_limit(client):
    for url in ["/api/chat", "/mcp"]:
        assert client.post(url, content=b"x" * 65537).status_code == 413


def test_duplicate_bearer(client):
    assert (
        client.get(
            "/api/cart",
            headers=[("Authorization", "Bearer x"), ("Authorization", "Bearer y")],
        ).status_code
        == 400
    )


def test_explicit_consent(client):
    authorize(client)
    with patch("planner.propose") as call:
        for field in ["remember", "use_model"]:
            assert (
                client.post(
                    "/api/chat", json={"message": "suggest lunch", field: "yes"}
                ).status_code
                == 422
            )
        call.assert_not_called()


def test_no_report_execution(client):
    assert client.post("/evals/report").status_code == 405
    assert client.get("/evals").status_code == 200
    assert "no-store" in client.get("/evals/report").headers["cache-control"]


def test_local_only(monkeypatch, tmp_path):
    monkeypatch.setattr(reporting, "ROOT", tmp_path)
    monkeypatch.delenv("TWIGGY_LOCAL_REPORTS", raising=False)
    reporting.save("local-groq.json", [], used=0)
    assert reporting.read_suite("groq") is None
    monkeypatch.setenv("TWIGGY_LOCAL_REPORTS", "1")
    assert reporting.read_suite("groq")["source"] == "Local run"
    (tmp_path / "local-groq.json").write_text("partial")
    assert "error" in reporting.read_suite("groq")


def fake(name, **args):
    return httpx.Response(
        200,
        json={
            "usage": {"total_tokens": 140},
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {"function": {"name": name, "arguments": json.dumps(args)}}
                        ]
                    }
                }
            ],
        },
    )


def test_complete_model_harness(client):
    replies = [
        fake("search_restaurants", query="biryani"),
        fake("ask_genie", topic="eta"),
    ] + [fake("search_restaurants", query="dosa", max_spice=2)] * 3
    with patch("planner.httpx.AsyncClient.post", side_effect=replies) as post:
        rows = verify_cases(client)
        assert post.await_count == 5
    assert all(r["passed"] and r["tokens"] == 140 for r in rows), rows
    assert "test-only" not in json.dumps(rows)


@pytest.mark.parametrize("status", [401, 429, 503])
def test_fallback_cannot_pass(client, status):
    with patch(
        "planner.httpx.AsyncClient.post", return_value=httpx.Response(status)
    ) as post:
        rows = verify_cases(client)
    assert post.await_count == 1 and not any(x["passed"] for x in rows)
    assert rows[1]["mode"] == "Skipped" and "unverified" in rows[0]["message"]


def test_private_fields_do_not_export(monkeypatch, tmp_path):
    monkeypatch.setattr(reporting, "ROOT", tmp_path)
    monkeypatch.setenv("TWIGGY_LOCAL_REPORTS", "1")
    reporting.save(
        "local-groq.json",
        [
            {
                "id": 1,
                "passed": False,
                "message": "test",
                "authorization": "private-value",
                "confirmation_id": "private-value",
            }
        ],
        token="private-value",
    )
    report = reporting.read_suite("groq")
    assert report["results"][0]["message"] == "test"
    assert "private-value" not in json.dumps(report)


def test_missing_key_clears_previous_run(monkeypatch, tmp_path):
    import live_groq

    monkeypatch.setattr(reporting, "ROOT", tmp_path)
    monkeypatch.setenv("TWIGGY_LOCAL_REPORTS", "1")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr("setup_ai.load_key", lambda: "")
    reporting.save("local-groq.json", [{"passed": True, "message": "old", "id": 1}])
    with pytest.raises(SystemExit, match="not verified"):
        live_groq.verify_groq(None)
    doc = reporting.read_suite("groq")
    assert doc["results"] == [] and doc["summary"]["used"] == 0


def test_groq_timeout(client):
    with patch(
        "planner.httpx.AsyncClient.post", side_effect=httpx.ReadTimeout("provider")
    ) as post:
        rows = verify_cases(client)
    assert post.await_count == 1 and not any(x["passed"] for x in rows)
    assert rows[0]["mode"] == "Model timed out"
