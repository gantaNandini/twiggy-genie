"""Real Streamable HTTP with the official Python MCP client."""

import asyncio
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def smoke(base):
    async with httpx.AsyncClient(base_url=base, timeout=20, trust_env=False) as http:
        assert (await http.post("/mcp", json={})).status_code == 401
        token = (
            (
                await http.post(
                    "/api/eval/token",
                    json={
                        "city": "Bengaluru",
                        "diet": "veg",
                        "allergens": ["peanut"],
                        "budget": 500,
                    },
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
                tools = (await client.list_tools()).tools
                required = {
                    "search_restaurants",
                    "get_menu",
                    "add_to_cart",
                    "view_cart",
                    "preview_order",
                    "place_order",
                    "track_order",
                    "cancel_order",
                }
                assert required.issubset({x.name for x in tools}), (
                    "Missing required tools"
                )
                assert all(x.inputSchema and x.outputSchema for x in tools)
                print("Typed tools:", ", ".join(x.name for x in tools))

                async def call(name, error=False, **args):
                    result = await client.call_tool(name, args)
                    assert result.isError == error, (name, result.content)
                    return result.structuredContent

                venues = (await call("search_restaurants", veg=True, max_price=350))[
                    "restaurants"
                ]
                assert venues and not any("description" in r for r in venues)
                sweets = await call(
                    "search_restaurants", dish_category="dessert", include_dishes=True
                )
                assert sweets["restaurants"]
                for r in sweets["restaurants"]:
                    assert all(
                        "peanut" not in d["allergens"]
                        and d["name"].split(" (")[0]
                        in {
                            "Chocolate Brownie",
                            "Fruit Custard",
                            "Gulab Jamun",
                            "Rasmalai",
                            "Peanut Chikki",
                        }
                        for d in r["matching_dishes"]
                    )
                assert not (await call("search_restaurants", query="briyani"))[
                    "restaurants"
                ]
                menu = await call("get_menu", restaurant_id="R007")
                assert "description" not in menu["restaurant"]
                await call("add_to_cart", error=True, dish_id="D0002")
                await call("add_to_cart", error=True, dish_id="D0001", quantity=2)
                await call("add_to_cart", dish_id="D0001")
                assert (await call("view_cart"))["total"] == 343
                await call("place_order", error=True)
                key = (await call("preview_order"))["confirmation_id"]
                order = (await call("place_order", confirmation_id=key))["order"]
                await call("place_order", error=True, confirmation_id=key)
                oid = order["order_id"]
                assert (await call("track_order", order_id=oid))["status"] == "PLACED"
                assert (await call("cancel_order", order_id=oid))[
                    "status"
                ] == "CANCELLED"
                print("MCP checkout, rejection, replay and cancellation passed")


if __name__ == "__main__":
    asyncio.run(smoke(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"))
