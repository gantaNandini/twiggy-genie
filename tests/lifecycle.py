"""Observe real-time lifecycle and the second-approval flow over HTTP."""

import json
import sys

import httpx

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
with httpx.Client(base_url=base, timeout=30) as cli:
    cli.headers["Authorization"] = (
        "Bearer "
        + cli.post(
            "/api/eval/token", json={"diet": "veg", "city": "Bengaluru", "budget": 2500}
        ).json()["token"]
    )
    cart = cli.post("/api/cart?dish_id=D0001&quantity=6").raise_for_status().json()
    assert cart["total"] == 2058
    key = cli.post("/api/orders/preview").raise_for_status().json()["confirmation_id"]
    first = (
        cli.post("/api/orders", json={"confirmation_id": key}).raise_for_status().json()
    )
    assert not first["order"]
    second = (
        cli.post(
            "/api/orders", json={"confirmation_id": first["second_confirmation_id"]}
        )
        .raise_for_status()
        .json()["order"]
    )
    statuses = []
    with cli.stream("GET", f"/api/orders/{second['order_id']}/events") as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if line.startswith("data:"):
                statuses.append(json.loads(line[6:])["status"])
                print(statuses[-1])
    assert statuses == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
