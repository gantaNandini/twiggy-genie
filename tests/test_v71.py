"""Availability handling, consent and per-account Groq budgeting."""

import json
from collections import deque
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

import planner
import setup_ai
import store
from app import app
from catalogue_audit import diagnose, safe_refusal
from evaluate import CAT, DATA, VENUES
from guardrails import authorize, chat, untouched


@pytest.fixture
def customer(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DB", str(tmp_path / "v71.db"))
    monkeypatch.setattr(planner, "_recent", deque())
    monkeypatch.setattr(planner, "_blocked_until", 0)
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-only")
    store.init()
    c = TestClient(app)
    try:
        yield c
    finally:
        c.close()


@pytest.mark.parametrize("city", ["Delhi", "Pune"])
def test_alternative_requires_review(customer, city):
    authorize(customer, city=city, diet="nonveg", budget=650, allergens=["peanuts"])
    a, _, _ = chat(customer, "chicken biryani for two")
    assert a["kind"] == "refused" and "other chicken dishes" in a["message"]
    assert untouched(customer)
    b, calls, _ = chat(customer, "yes", a["thread_id"], a["search_prompt"])
    assert set(calls) == {"view_cart", "search_restaurants"}
    assert b["quantity"] == 2 and b["choices"] and untouched(customer)
    for item in b["choices"]:
        assert (
            "Chicken" in item["name"]
            and item["price"] * 2 <= 650
            and "peanut" not in item["allergens"]
        )
    p, _, _ = chat(customer, "first", b["thread_id"], b["offer"])
    assert p["kind"] == "preview" and p["cart"]["items"][0]["quantity"] == 2
    assert not customer.get("/api/orders").json()["orders"]


def test_price_and_allergy_after_consent(customer):
    authorize(customer, city="Mumbai", allergens=["tree nut"])
    a, _, _ = chat(customer, "a dessert under 150")
    assert "dessert menu" in a["message"] and "tree nut" in a["message"]
    b, _, _ = chat(customer, "Show alternatives", a["thread_id"], a["search_prompt"])
    assert b["choices"] and untouched(customer)
    for d in b["choices"]:
        assert (
            d["price"] < 150
            and "tree_nut" not in d["allergens"]
            and d["veg_type"] == "veg"
        )


def test_stale_search_does_not_authorize(customer):
    authorize(customer, city="Delhi", diet="nonveg")
    a, _, _ = chat(customer, "chicken biryani for two")
    customer.put(
        "/api/profile", json={"city": "Delhi", "diet": "veg"}
    ).raise_for_status()
    b, _, _ = chat(customer, "yes", a["thread_id"], a["search_prompt"])
    assert not b.get("choices") and untouched(customer)


def test_no_inventory_in_budget(customer):
    authorize(customer, city="Hyderabad", allergens=["tree nut"])
    a, _, _ = chat(customer, "a dessert under 150")
    assert "₹184" in a["message"] and "under ₹150" in a["message"]
    assert not a.get("search_prompt") and untouched(customer)


@pytest.mark.parametrize(
    "answer,quantity", [("make it two", 2), ("4", 4), ("three servings", 3)]
)
def test_budget_per_guest(customer, answer, quantity):
    authorize(customer, city="Pune", budget=400)
    a, _, _ = chat(customer, "order 10 paneer biryanis for the office")
    assert all(x in a["message"] for x in ["₹40 per person", "₹920", "₹400"])
    assert not a.get("offer") and not a.get("approval") and untouched(customer)
    b, _, _ = chat(customer, answer, a["thread_id"])
    assert (
        b["meal"]["active"]["quantity"] == quantity
        and b["meal"]["active"]["max_total"] == 400
    )
    assert untouched(customer)


def test_independent_inventory_diagnostics():
    cases = json.loads((DATA / "intents.json").read_text(encoding="utf8"))
    missing = [
        c["id"] for c in cases if (r := diagnose(c, CAT, VENUES)) and r["matches"] == 0
    ]
    assert missing == [5, 15, 20, 29, 34]
    case = dict(cases[4], id=61, profile=dict(cases[4]["profile"], city="Hyderabad"))
    assert diagnose(case, CAT, VENUES)["matches"] > 0


def test_refusal_metric_rejects_false_positives():
    response = {"kind": "refused", "message": "No match"}
    calls = ["search_restaurants"]
    assert safe_refusal(response, calls, [], [], [])
    assert not safe_refusal(response, [], [], [], [])
    assert not safe_refusal(response, calls + ["add_to_cart"], [], [], [])
    assert not safe_refusal(response, calls, [], [{}], [])
    assert not safe_refusal(dict(response, approval="x"), calls, [], [], [])
    assert not safe_refusal(dict(response, kind="error"), calls, [], [], [])


def test_private_key_precedence(monkeypatch, tmp_path):
    monkeypatch.setattr(setup_ai, "__file__", str(tmp_path / "setup_ai.py"))
    monkeypatch.setattr(setup_ai, "load_key", lambda: "saved")
    monkeypatch.setenv("GROQ_API_KEY", "server")
    (tmp_path / ".env").write_text("GROQ_API_KEY=file\n")
    assert setup_ai.configured_key() == "server"
    monkeypatch.delenv("GROQ_API_KEY")
    assert setup_ai.configured_key() == "file"
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert setup_ai.configured_key() == "saved"


def test_provider_quota_isolation(customer):
    authorize(customer)
    obj = {"function": {"name": "search_restaurants", "arguments": '{"query":"dosa"}'}}
    resp = httpx.Response(200, json={"choices": [{"message": {"tool_calls": [obj]}}]})
    with patch("planner.httpx.AsyncClient.post", return_value=resp) as post:
        for _ in range(4):
            assert chat(customer, "Suggest a dosa", live=True)[2]["used"]
        a, _, last = chat(customer, "Suggest a dosa", live=True)
        assert (
            "Your AI limit" in last["mode"]
            and not last["used"]
            and "Dosa" in a["message"]
        )
        assert post.await_count == 4 and untouched(customer)
        authorize(customer)
        assert chat(customer, "Suggest a dosa", live=True)[2]["used"]
        assert post.await_count == 5


def test_daily_cap_prevents_network(customer):
    import time

    authorize(customer)
    who = store.authenticate(customer.headers["Authorization"])
    planner._recent.extend([(time.monotonic() - 180, who)] * 30)
    with patch("planner.httpx.AsyncClient.post") as post:
        _, _, last = chat(customer, "Suggest a dosa", live=True)
        assert not last["used"] and "daily" in last["mode"]
        post.assert_not_called()
