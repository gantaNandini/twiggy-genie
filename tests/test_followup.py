"""Offline checks for a provider rejecting a comparison after a successful search."""

import json
from collections import deque
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

import planner
import store
from app import app
from live_groq import verify_cases
from security import RateWindow


def search(query):
    args = {"query": query}
    if query == "dosa":
        args["max_spice"] = 2
    fn = {"name": "search_restaurants", "arguments": json.dumps(args)}
    return httpx.Response(
        200, json={"choices": [{"message": {"tool_calls": [{"function": fn}]}}]}
    )


def test_http_400_does_not_echo_provider_body():
    error = {
        "code": "tool_use_failed",
        "message": "private text",
        "failed_generation": "private payload",
    }
    assert (
        planner.rejected_request(httpx.Response(400, json={"error": error}))
        == "Model service error 400 (tool generation failed)"
    )
    for value in ("private", [], {"error": {"code": "private", "message": "private"}}):
        assert "private" not in planner.rejected_request(
            httpx.Response(400, json=value)
        )
    assert "unclassified" in planner.rejected_request(
        httpx.Response(400, text="private")
    )


@pytest.mark.parametrize("status", [400, 429])
def test_second_prompt_rejected(monkeypatch, tmp_path, status):
    monkeypatch.setattr(store, "DB", str(tmp_path / "lab.db"))
    monkeypatch.setattr(app, "window", RateWindow())
    monkeypatch.setenv("GROQ_API_KEY", "mock-only")
    monkeypatch.setattr(planner, "_recent", deque())
    monkeypatch.setattr(planner, "_blocked_until", 0)
    store.init()
    client = TestClient(app)
    try:
        failure = httpx.Response(
            status,
            json={
                "error": {
                    "message": "Tool call validation failed: private",
                    "failed_generation": "private",
                }
            },
        )
        responses = [search("biryani"), failure] + [search("dosa") for _ in range(3)]
        with patch("planner.httpx.AsyncClient.post", side_effect=responses) as post:
            rows = verify_cases(client)
        assert rows[0]["passed"] and not rows[1]["passed"] and not rows[1]["used"]
        assert "private" not in json.dumps(rows)
        assert "quickest" in rows[1]["message"] and "minutes" in rows[1]["message"]
        if status == 400:
            assert "tool arguments rejected" in rows[1]["mode"]
            assert all(r["passed"] for r in rows[2:])
            assert post.await_count == 5
        else:
            assert post.await_count == 2 and all(
                r["mode"] == "Skipped" for r in rows[2:]
            )
    finally:
        client.close()
