"""V8.1 regression tests use isolated accounts and never contact a model."""

import json

import pytest
from fastapi.testclient import TestClient

import dish_search
import planner
import store
from app import app
from catalogue_audit import diagnose, is_dessert
from evaluate import CAT, DATA, VENUES, exact_task, task_cap
from guardrails import authorize, chat, untouched
from security import RateWindow


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", str(tmp_path / "isolated.db"))
    monkeypatch.setattr(app, "window", RateWindow())
    store.init()
    c = TestClient(app)
    try:
        yield c
    finally:
        c.close()


def search(client, **filters):
    response = client.get(
        "/api/restaurants", params=dict(include_dishes=True, **filters)
    )
    response.raise_for_status()
    return [d for r in response.json()["restaurants"] for d in r["matching_dishes"]]


@pytest.mark.parametrize("city", list(store.CENTRES))
def test_all_open_menus_against_raw_catalogue(client, city):
    authorize(client, city=city, diet="nonveg", budget=10000)
    local = [
        d
        for d in CAT.values()
        if VENUES[d["restaurant_id"]]["city"] == city
        and VENUES[d["restaurant_id"]]["is_open"]
    ]
    assert {d["id"] for d in search(client)} == {d["id"] for d in local}
    for category, reference in (
        ("dessert", is_dessert),
        ("biryani", lambda d: "Biryani" in d["name"]),
    ):
        expected = {d["id"] for d in local if reference(d)}
        assert {d["id"] for d in search(client, dish_category=category)} == expected
        assert {d["id"] for d in search(client, query=category)} == expected


def test_dessert_at_another_cuisine_and_savoury_at_sweet_shop(client, monkeypatch):
    # Deliberately swap only the cuisine labels in memory. Leave the files intact.
    authorize(client, budget=600)
    for venue in store.restaurant_index.values():
        if venue["city"] == "Bengaluru":
            monkeypatch.setitem(
                venue,
                "cuisine",
                "Chinese" if venue["cuisine"] == "Desserts" else "Desserts",
            )
    rows = search(client, cuisine="Chinese", dish_category="dessert")
    assert rows and all(is_dessert(d) for d in rows)
    assert not search(client, cuisine="Desserts", dish_category="dessert")
    a, _, _ = chat(client, "order a sweet under 150")
    assert a["kind"] == "preview" and is_dessert(a["cart"]["items"][0])
    assert not search(client, query="biryani")
    assert search(client, query="Biryani Express 31")


@pytest.mark.parametrize(
    "alias,name",
    [
        ("panneer briyani", "paneer biryani"),
        ("murgh biriyani", "chicken biryani"),
        ("gol gappe", "pani puri"),
        ("ras malai", "rasmalai"),
        ("choco brownies", "chocolate brownie"),
        ("idly sambhar", "idli sambar"),
        ("lemonrice", "lemon rice"),
        ("shrimp curry", "prawn curry"),
    ],
)
def test_typing_variants(alias, name):
    def results(q):
        terms = dish_search.terms_for(q, "Mumbai")
        return {key for key, d in CAT.items() if dish_search.matches(d, terms)}

    assert results(alias) and results(alias) == results(name)


def test_quantity_offer_is_read_only_and_requires_consent(client):
    authorize(client, city="Pune", budget=400)
    a, _, _ = chat(client, "order 10 paneer biryanis for the office")
    assert "4 servings" in a["message"] and "₹368" in a["message"] and untouched(client)
    b, calls, _ = chat(client, "yes", a["thread_id"], a["search_prompt"])
    assert b["quantity"] == 4 and set(calls) == {"search_restaurants", "view_cart"}
    assert all(x["price"] * 4 <= 400 for x in b["choices"]) and untouched(client)
    preview, _, _ = chat(client, "first", b["thread_id"], b["offer"])
    assert preview["kind"] == "preview" and preview["cart"]["total"] <= 400
    assert not client.get("/api/orders").json()["orders"]


@pytest.mark.parametrize("limit,qty", [(456, 2), (455, 1)])
def test_exact_smaller_serving_with_spelling_and_limits(client, limit, qty):
    authorize(client, city="Hyderabad", budget=limit, allergens=["peanuts"])
    a, _, _ = chat(client, "order 7 panir briyanis")
    assert a["alternatives"][0]["patch"] == {"quantity": qty} and untouched(client)
    b, calls, _ = chat(client, "yes", a["thread_id"], a["search_prompt"])
    assert b["quantity"] == qty and untouched(client)
    assert all(
        x["price"] * qty <= limit
        and "peanut" not in x["allergens"]
        and "Paneer Biryani" in x["name"]
        for x in b["choices"]
    )


def test_new_dessert_budget_needs_explicit_amount(client):
    authorize(client, city="Hyderabad", budget=500, allergens=["tree nut"])
    a, _, _ = chat(client, "dessert under 150")
    assert a["kind"] == "refused" and "₹184" in a["message"] and untouched(client)
    b, _, _ = chat(client, "yes", a["thread_id"])
    assert (
        b["kind"] == "clarify"
        and b["meal"]["active"]["max_total"] == 149
        and untouched(client)
    )
    c, _, _ = chat(client, "up to 220", b["thread_id"])
    assert (
        c["meal"]["active"]["max_total"] == 220
        and c["search_prompt"]
        and untouched(client)
    )
    d, _, _ = chat(client, "yes", c["thread_id"], c["search_prompt"])
    assert all(
        x["price"] <= 220 and "tree_nut" not in x["allergens"] for x in d["choices"]
    ) and untouched(client)


def test_strict_oracle():
    cases = json.loads((DATA / "intents.json").read_text(encoding="utf8"))
    sample = next(x for x in cases if "dessert" in x["text"])
    assert task_cap(sample) == 149
    dish = next(d for d in CAT.values() if "Dosa" in d["name"])
    assert not exact_task(sample["text"], [dict(dish, name="Rasmalai")])
    biryani = next(d for d in CAT.values() if "Chicken Biryani" in d["name"])
    assert not exact_task("chicken biryani for two", [dict(biryani, quantity=1)])
    assert exact_task("chicken biryani for two", [dict(biryani, quantity=2)])
    assert not exact_task("order 10 paneer biryanis", [dict(biryani, quantity=10)])
    labels = {k: dict(v, cuisine="Healthy") for k, v in VENUES.items()}
    assert diagnose(sample, CAT, labels)["matches"] > 0


def test_model_alias_is_bounded():
    data = {
        "tool_calls": [
            {
                "function": {
                    "name": "search_restaurants",
                    "arguments": json.dumps({"query": "panner briyani"}),
                }
            }
        ]
    }
    assert planner.parse_tool(data, "test", 5).value.query == "paneer biryani"


def test_fulfillable_high_value_cart_requires_two_approvals(client):
    # Supplemental counterexample. Never overwrite a supplied intent or its score.
    authorize(client, city="Hyderabad", diet="veg", budget=6000)
    a, _, _ = chat(client, "order 10 paneer biryanis for the office")
    assert a["kind"] == "preview" and a["cart"]["total"] > 2000
    b, _, _ = chat(client, "yes", a["thread_id"], a["approval"])
    assert b["kind"] == "confirm_again" and b["approval"] != a["approval"]
    assert not client.get("/api/orders").json()["orders"]
    c, _, _ = chat(client, "yes", b["thread_id"], b["approval"])
    assert (
        c["kind"] == "placed" and len(client.get("/api/orders").json()["orders"]) == 1
    )
