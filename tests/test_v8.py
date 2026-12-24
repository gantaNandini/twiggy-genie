"""Hosting policy and cart feedback without credentials or a live provider."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import pg_store
import store
from app import app
from guardrails import authorize, chat
from security import RateWindow


@pytest.fixture
def customer(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", str(tmp_path / "demo.db"))
    monkeypatch.setattr(app, "window", RateWindow())
    store.init()
    c = TestClient(app)
    authorize(c, budget=500, allergens=["peanut"])
    yield c
    c.close()


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "sqlite:///tmp/demo.db",
        "postgresql://test:example@host/db",
        "postgresql://test:example@host/db?sslmode=disable",
    ],
)
def test_host_cannot_silently_use_temporary_storage(monkeypatch, tmp_path, bad):
    path = tmp_path / "forbidden.db"
    monkeypatch.setattr(store, "HOSTED", True)
    monkeypatch.setattr(store, "DB", str(path))
    monkeypatch.setenv("DATABASE_URL", bad)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        store.init()
    assert not path.exists()


def test_neon_endpoint_and_driver_binding():
    pg_store.validate_url(
        "postgresql://test:example@db-pooler.example.org/db?sslmode=require&channel_binding=require"
    )

    class Conn:
        def execute(self, sql, args):
            return (sql, args)

    value = ("text?with'quote",)
    assert pg_store.Queries(Conn()).execute("SELECT ?", value) == ("SELECT %s", value)


def test_readiness_safe(customer, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "placeholder-test-value")
    r = customer.get("/ready")
    assert r.json()["storage"] == "sqlite" and r.json()["release"] == "v8.1"
    assert (
        "placeholder-test-value" not in r.text
        and "no-store" in r.headers["cache-control"]
    )
    assert customer.get("/health").json() == {"ok": True}


def test_blocked_meal_explains_totals_without_changing_cart(customer):
    first, _, _ = chat(customer, "dosa")
    key = first["thread_id"]
    before = customer.get("/api/cart").json()
    assert before["total"] > 200
    customer.post(
        "/api/chat",
        json=dict(
            message="Change my limit",
            thread_id=key,
            approval=first["approval"],
            adjust={"max_total": 200},
            remember=True,
        ),
    ).raise_for_status()
    result, calls, _ = chat(customer, "Review cart", key)
    assert result["kind"] == "refused" and "approval" not in result
    assert (
        "₹200" in result["message"] and str(before["total"] - 200) in result["message"]
    )
    assert set(calls) == {"view_cart", "search_restaurants"}
    assert result["conflict"]["alternatives"]
    assert all(
        item["total"] <= 200 and "peanut" not in item["allergens"]
        for item in result["conflict"]["alternatives"]
    )
    assert "address" not in result["conflict"]
    assert (
        customer.post(
            "/api/orders", json={"confirmation_id": first["approval"]}
        ).status_code
        == 409
    )
    assert customer.get("/api/cart").json() == before


def test_required_files_and_no_paid_resources():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "vercel.json").read_text())
    assert config["framework"] == "fastapi"
    assert config["env"]["TWIGGY_HOSTED"] == "1"
    assert "DATABASE_URL" not in config["env"] and "GROQ_API_KEY" not in config["env"]
    assert config["functions"]["app.py"]["maxDuration"] >= 90
