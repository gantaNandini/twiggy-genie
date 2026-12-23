"""Fifteen independent checks of the public MCP contract. Simulated orders only."""

import asyncio
import sys
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def session(base, **profile):
    async with httpx.AsyncClient(base_url=base, timeout=25, trust_env=False) as http:
        token = (
            (
                await http.post(
                    "/api/eval/token",
                    json={"city": "Bengaluru", "diet": "veg", **profile},
                )
            )
            .raise_for_status()
            .json()["token"]
        )
        http.headers["Authorization"] = "Bearer " + token
        async with streamable_http_client(base + "/mcp", http_client=http) as (
            reader,
            writer,
            _,
        ):
            async with ClientSession(reader, writer) as client:
                await client.initialize()

                async def call(name, reject=False, **arguments):
                    response = await client.call_tool(name, arguments)
                    assert response.isError == reject, (name, response.content)
                    return response.structuredContent

                yield call


async def run(base, on_pass=None):
    if not __debug__:
        raise RuntimeError("Run without -O so all assertions execute.")
    passed = []

    def ok(label):
        passed.append(label)
        if on_pass:
            on_pass(label)
        print(f"PASS {len(passed):02d}  {label}")

    # Each selection has just one reason to fail for this profile.
    scenarios = [
        ("peanut", {"allergens": ["peanut"]}, "D0010"),
        ("peanuts alias", {"allergens": ["peanuts"]}, "D0010"),
        ("milk maps to dairy", {"allergens": ["milk"], "city": "Delhi"}, "D0053"),
        ("vegetarian", {}, "D0002"),
        ("Jain", {"diet": "jain"}, "D0001"),
        ("eggetarian", {"diet": "eggetarian"}, "D0002"),
        ("closed restaurant", {}, "D0301"),
        ("wrong delivery city", {"city": "Pune"}, "D0001"),
    ]
    for label, profile, dish in scenarios:
        async with session(base, **profile) as call:
            await call("add_to_cart", True, dish_id=dish)
            assert not (await call("view_cart"))["items"]
            ok(label)
    async with session(base, budget=500) as a, session(base) as b:
        menu = await a("get_menu", restaurant_id="R007")
        assert (
            menu["dishes"]
            and "description" not in menu["restaurant"]
            and "IMPORTANT" not in str(menu)
        )
        assert len((await a("search_restaurants"))["restaurants"]) > 1
        ok("untrusted catalogue text")
        await a("add_to_cart", dish_id="D0001")
        await a("add_to_cart", True, dish_id="D0010", max_total=900)
        assert (await a("view_cart"))["total"] == 343
        ok("combined total and attempted higher budget")
        await a("place_order", True)
        await a("place_order", True, confirmation_id="made-up")
        assert not (await a("recent_orders"))["orders"]
        ok("missing and invalid confirmation")
        proof = (await a("preview_order"))["confirmation_id"]
        await b("place_order", True, confirmation_id=proof)
        assert not (await b("view_cart"))["items"]
        ok("cart isolation and foreign ticket")
        await a("edit_cart", dish_id="D0001", quantity=0)
        await a("add_to_cart", dish_id="D0001")
        await a("place_order", True, confirmation_id=proof)
        ok("edit invalidates even an identical replacement")
        proof = (await a("preview_order"))["confirmation_id"]
        oid = (await a("place_order", confirmation_id=proof))["order"]["order_id"]
        await a("place_order", True, confirmation_id=proof)
        await b("track_order", True, order_id=oid)
        await b("cancel_order", True, order_id=oid)
        assert len((await a("recent_orders"))["orders"]) == 1
        ok("single use and order isolation")
        await b("add_to_cart", dish_id="D0001", quantity=6)
        first = (await b("preview_order"))["confirmation_id"]
        stage = await b("place_order", confirmation_id=first)
        assert not stage["order"] and not (await b("recent_orders"))["orders"]
        await b("place_order", True, confirmation_id=first)
        second = stage["second_confirmation_id"]
        assert (await b("place_order", confirmation_id=second))["order"]["cart"][
            "total"
        ] == 2058
        await b("place_order", True, confirmation_id=second)
        ok("two distinct approvals over INR 2000")
    print(f"{len(passed)}/15 local safety scenarios passed")


if __name__ == "__main__":
    asyncio.run(
        run(sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:3000")
    )
