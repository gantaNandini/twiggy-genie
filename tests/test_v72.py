"""Login-first routing, profile validation and session isolation."""

import re

import pytest
from fastapi.testclient import TestClient

import store
import web_session as web
from app import app
from security import RateWindow

CREDS = {"email": "test@example.org", "password": "pass-123-xyz"}
FOOD = {
    "city": "Hyderabad",
    "address": "HITEC City",
    "diet": "eggetarian",
    "allergens": ["peanut"],
    "budget": 375,
}
WEB = {web.HEADER: "start"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DB", str(tmp_path / "entry.db"))
    monkeypatch.setattr(app, "window", RateWindow())
    store.init()
    c = TestClient(app, base_url="https://testserver")
    yield c
    c.close()


def page_header(client):
    page = client.get("/")
    assert "no-store" in page.headers["cache-control"]
    return {
        web.HEADER: re.search('name="twiggy-session" content="([^"]+)"', page.text)[1]
    }


def test_login_first_and_logout(client):
    assert page_header(client) == WEB
    assert 'id="credentials"' in client.get("/").text
    assert client.get("/static/index.html").status_code == 404
    assert client.get("/pages/app.html").status_code == 404
    assert client.get("/api/cart").status_code == 401
    response = client.post("/api/signup", json=CREDS, headers=WEB)
    assert response.json() == {"ok": True}
    cookie = response.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ["httponly", "secure", "samesite=lax"])
    raw = client.cookies[web.COOKIE]
    assert raw not in client.get("/").text
    assert 'id="setup"' in client.get("/").text
    tag = page_header(client)
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers=WEB).status_code == 401
    assert client.put("/api/onboarding", headers=tag, json=FOOD).status_code == 200
    assert 'id="query"' in client.get("/").text
    assert client.get("/api/cart", headers=tag).status_code == 200
    assert client.post("/mcp", headers=tag).status_code == 401
    assert client.post("/api/logout", headers=tag).status_code == 200
    assert web.COOKIE not in client.cookies and page_header(client) == WEB
    assert not store.authenticate("Bearer " + raw)
    assert (
        client.post(
            "/api/login", headers=WEB, json=dict(CREDS, email="TEST@example.org")
        ).status_code
        == 200
    )
    assert 'id="query"' in client.get("/").text
    assert client.get("/api/cart", headers=tag).status_code == 401
    profile = client.get("/api/profile", headers=page_header(client)).json()
    assert profile["onboarded"] and profile["profile"]["budget"] == 375


def test_pending_profile_cannot_skip_setup(client):
    token = client.post("/api/signup", json=dict(CREDS, profile=FOOD)).json()["token"]
    auth = {"Authorization": "Bearer " + token}
    for method, path in [
        ("PUT", "/api/profile"),
        ("GET", "/api/cart"),
        ("GET", "/api/chats"),
        ("POST", "/api/chat"),
        ("GET", "/api/restaurants"),
        ("POST", "/api/orders"),
        ("GET", "/api/dishes/D0001/journey"),
        ("POST", "/mcp"),
        ("POST", "/mcp/"),
    ]:
        assert client.request(method, path, headers=auth, json=FOOD).status_code == 403
    assert not client.get("/api/profile", headers=auth).json()["onboarded"]
    assert client.put("/api/onboarding", headers=auth, json=FOOD).status_code == 200
    assert (
        client.put(
            "/api/onboarding", headers=auth, json=dict(FOOD, budget=3)
        ).status_code
        == 409
    )
    assert client.get("/api/profile", headers=auth).json()["profile"]["budget"] == 375
    assert client.get("/api/cart", headers=auth).status_code == 200


def test_reject_missing_and_incorrect_values(client):
    assert (
        client.post("/api/signup", json=dict(CREDS, password=" " * 9)).status_code
        == 409
    )
    client.post("/api/signup", json=CREDS, headers=WEB)
    tag = page_header(client)
    incomplete = [{k: v for k, v in FOOD.items() if k != field} for field in FOOD]
    invalid = [
        dict(FOOD, **change)
        for change in [
            {"address": "   "},
            {"allergens": ["unsupported"]},
            {"diet": "random"},
            {"city": "Atlantis"},
            {"budget": True},
            {"budget": -1},
            {"budget": 2.5},
            {"budget": 100001},
        ]
    ]
    for body in incomplete + invalid:
        assert client.put("/api/onboarding", headers=tag, json=body).status_code == 422
    assert client.get("/api/cart", headers=tag).status_code == 403
    assert (
        client.put(
            "/api/onboarding", headers=tag, json=dict(FOOD, allergens=[])
        ).status_code
        == 200
    )


def test_upgrade_unchanged_profile_keeps_cart(client):
    store.create(store.Profile(**FOOD), CREDS["email"], CREDS["password"])
    with store.db(True) as c:
        c.execute("DROP TABLE account_setup")
        c.execute("UPDATE users SET cart=?", ('{"D1892":1}',))
    store.init()
    client.post("/api/login", json=CREDS, headers=WEB)
    tag = page_header(client)
    assert client.get("/api/profile", headers=tag).json()["review_saved"]
    assert client.put("/api/onboarding", headers=tag, json=FOOD).status_code == 200
    with store.db() as c:
        assert c.execute("SELECT cart FROM users").fetchone()[0] == '{"D1892":1}'
    store.init()
    assert 'id="query"' in client.get("/").text


def test_eval_account_is_never_a_browser_login(client):
    r = client.post("/api/eval/token", json=FOOD, headers=WEB)
    assert web.COOKIE not in client.cookies
    token = r.json()["token"]
    assert (
        client.get(
            "/api/cart", headers={"Authorization": "Bearer " + token}
        ).status_code
        == 200
    )
    client.cookies.set(web.COOKIE, token)
    assert (
        client.get("/api/cart", headers={web.HEADER: web.tag(token)}).status_code == 401
    )
    assert page_header(client) == WEB


def test_expiry_returns_to_login(client):
    client.post("/api/signup", json=CREDS, headers=WEB)
    tag = page_header(client)
    with store.db(True) as c:
        c.execute("UPDATE sessions SET expires=0")
    assert client.get("/api/profile", headers=tag).status_code == 401
    assert page_header(client) == WEB
