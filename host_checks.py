"""Operator checks for an owned Vercel project. No API keys needed on the PC."""

import secrets
import time
from urllib.parse import urlsplit

import httpx


def ask_url():
    base = input("Paste your production HTTPS URL without /mcp: ").strip().rstrip("/")
    parts = urlsplit(base)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.path
        or parts.query
        or parts.fragment
        or "\\" in base
    ):
        raise SystemExit("Use your root HTTPS address without a path or credentials.")
    return base


def get_ready(client):
    start = time.perf_counter()
    data = client.get("/ready").raise_for_status().json()
    if not (
        data.get("ok")
        and data.get("storage") == "postgresql"
        and data.get("boot")
        and data.get("release") == "v8.1"
    ):
        raise SystemExit(
            "Expected V8.1 and a working PostgreSQL connection. Review the production environment."
        )
    print(
        f"V8.1 PostgreSQL ready in {time.perf_counter() - start:.2f}s. Groq configured: {data['groq_configured']}"
    )
    return data


def seed(client):
    """Keep random credentials only in the current process, never on disk."""
    from guardrails import chat

    info = get_ready(client)
    creds = {
        "email": secrets.token_hex(12) + "@example.org",
        "password": secrets.token_urlsafe(24),
    }
    token = client.post("/api/signup", json=creds).raise_for_status().json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    assert client.get("/api/cart").status_code == 403
    profile = dict(
        city="Bengaluru",
        address="Demo landmark",
        diet="veg",
        allergens=["peanut"],
        budget=500,
    )
    client.put("/api/onboarding", json=profile).raise_for_status()
    answer, _, _ = chat(client, "something nice")
    key = answer["thread_id"]
    client.post("/api/cart?dish_id=D0001").raise_for_status()
    ticket = (
        client.post("/api/orders/preview").raise_for_status().json()["confirmation_id"]
    )
    order = (
        client.post("/api/orders", json={"confirmation_id": ticket})
        .raise_for_status()
        .json()["order"]
    )
    client.post("/api/cart?dish_id=D0001").raise_for_status()
    return info["boot"], creds, profile, key, order["order_id"], ticket


def verify(client, state):
    previous, creds, profile, key, oid, ticket = state
    current = get_ready(client)
    assert client.get("/api/cart").raise_for_status().json()["total"] == 343
    client.headers.pop("Authorization")
    token = client.post("/api/login", json=creds).raise_for_status().json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    profile_now = client.get("/api/profile").raise_for_status().json()
    assert profile_now["onboarded"] and all(
        profile_now["profile"][k] == v for k, v in profile.items()
    )
    assert (
        client.get("/api/chats/" + key).raise_for_status().json()["turns"][0]["prompt"]
        == "something nice"
    )
    assert client.get("/api/orders/" + oid).raise_for_status().json()["order_id"] == oid
    assert (
        client.post("/api/orders", json={"confirmation_id": ticket}).status_code == 409
    )
    assert client.get("/api/cart").raise_for_status().json()["total"] == 343
    assert len(client.get("/api/orders").raise_for_status().json()["orders"]) == 1
    print(
        "Saved login, session, profile, chat, simulated order, cart and replay protection passed."
    )
    if previous == current["boot"]:
        raise SystemExit(
            "Same process. Data is present but a separate instance has not been verified."
        )
    print("Confirmed data across distinct app instances.")


def remote_probe():
    if not __debug__:
        raise SystemExit("Use Python without -O.")
    print(
        "Creates a synthetic account and one simulated order in your hosted database."
    )
    with httpx.Client(base_url=ask_url(), timeout=95, trust_env=False) as client:
        state = seed(client)
        input(
            "Leave this window open. Redeploy the SAME production commit in Vercel. When Ready, press Enter. "
        )
        verify(client, state)


def groq():
    from live_groq import verify_cases

    if not __debug__:
        raise SystemExit("Use Python without -O.")
    print("Uses up to five calls on the server's Groq quota. Test only your own app.")
    with httpx.Client(base_url=ask_url(), timeout=95, trust_env=False) as c:
        if not get_ready(c)["groq_configured"]:
            raise SystemExit("Add GROQ_API_KEY to Production and redeploy.")
        rows = verify_cases(c)
    for r in rows:
        print(
            "PASS" if r["passed"] else "UNVERIFIED",
            r["group"],
            r["mode"],
            r.get("model", ""),
        )
    passed = sum(r["passed"] for r in rows)
    print(f"Hosted model checks: {passed}/{len(rows)}")
    if passed != len(rows):
        raise SystemExit("Some hosted model calls remain unverified.")
