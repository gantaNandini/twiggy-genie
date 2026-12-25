import json
import re
from contextlib import nullcontext

from fastapi.testclient import TestClient

import store
from app import app
from security import RateWindow


def test_cancel_it_cancels_the_placed_order(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB", str(tmp_path / "demo.db"))
    monkeypatch.setattr(app, "window", RateWindow())
    store.init()
    with nullcontext(TestClient(app)) as web:
        token = web.post("/api/eval/token", json={"diet": "veg", "budget": 500}).json()["token"]
        head = {"Authorization": "Bearer " + token}

        def say(message, **extra):
            body = {"message": message, **extra}
            return web.post("/api/chat", json=body, headers=head).text

        preview = say("something spicy under 300")
        approval = json.loads(re.search(r'"approval": "([^"]+)"', preview).expand(r'"\1"'))
        assert "placed" in say("yes", approval=approval)
        say("Can you cancel it")
        orders = web.get("/api/purchases", headers=head).json()
        assert "CANCELLED" in str(orders).upper()
