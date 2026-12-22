import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import commerce as c
import store as s
from app import app
from evaluate import turn
from genie import parse


class Checkout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.original = s.DB
        s.DB = str(Path(cls.directory.name) / "unit.db")
        cls.http = TestClient(app).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.http.__exit__(None, None, None)
        s.DB = cls.original
        cls.directory.cleanup()

    def setUp(self):
        from collections import deque

        for target, initial in [
            ("planner._recent", deque()),
            ("planner._blocked_until", 0.0),
        ]:
            mock = patch(target, initial)
            mock.start()
            self.addCleanup(mock.stop)
        self.new()

    def new(self, **profile):
        tok = s.create(s.Profile(**profile))["token"]
        self.http.headers["Authorization"] = "Bearer " + tok
        owner = s.authenticate("Bearer " + tok)
        s.uid.set(owner)
        return owner

    def test_catalogue_and_injection(self):
        self.assertEqual((len(s.restaurant_index), len(s.dish_index)), (120, 3000))
        self.assertFalse(any("description" in r for r in s.restaurant_index.values()))
        self.assertNotIn("IMPORTANT", c.get_menu("R007").model_dump_json())
        self.assertGreater(len(c.search_restaurants().restaurants), 1)

    def test_search(self):
        self.new(lat=13.04221, lng=77.61355)
        results = c.search_restaurants(
            cuisine="South Indian", veg=True, min_rating=4.6, max_price=343, max_eta=10
        )
        self.assertIn("R001", [v.id for v in results.restaurants])
        for r in results.restaurants:
            self.assertTrue(
                r.rating >= 4.6 and r.is_open and r.cuisine == "South Indian"
            )
            self.assertLessEqual(r.recommended.price, 343)
            self.assertLessEqual(r.recommended.eta_minutes, 10)
        self.assertEqual(c.get_menu("R001").dishes[0].eta_minutes, 10)

    def test_budget_across_lines(self):
        self.new(budget=500)
        c.add_to_cart("D0001")
        with self.assertRaises(s.Rule):
            c.add_to_cart("D0003")
        self.assertEqual(c.view_cart().total, 343)

    def test_exclusions(self):
        self.new(diet="nonveg", allergens=["tree nuts"])
        with self.assertRaisesRegex(s.Rule, "tree_nut"):
            c.add_to_cart("D0003")
        self.new(diet="jain")
        with self.assertRaises(s.Rule):
            c.add_to_cart("D0001")
        c.add_to_cart("D0003")
        self.new(diet="eggetarian")
        with self.assertRaises(s.Rule):
            c.add_to_cart("D0002")
        self.new(diet="veg")
        with self.assertRaises(s.Rule):
            c.add_to_cart("D0002", diet="nonveg")

    def test_restrictions_across_edits(self):
        c.add_to_cart("D0001", max_total=500, exclude_allergens=["gluten"])
        with self.assertRaises(s.Rule):
            c.edit_cart("D0001", 2)
        with self.assertRaises(s.Rule):
            c.add_to_cart("D0003", replace_dish_id="D0001")
        self.assertEqual(c.view_cart().items[0].id, "D0001")

    def test_closed_and_wrong_city(self):
        r = next(r for r in s.restaurant_index.values() if not r["is_open"])
        self.new(city=r["city"], diet="nonveg")
        with self.assertRaisesRegex(s.Rule, "closed"):
            c.add_to_cart(s.menus[r["id"]][0]["id"])
        self.new(city="Delhi", diet="nonveg")
        with self.assertRaisesRegex(s.Rule, "city"):
            c.add_to_cart("D0001")

    def test_closes_before_placement(self):
        c.add_to_cart("D0001")
        key = c.preview_order().confirmation_id
        with patch.dict(s.restaurant_index["R001"], is_open=False):
            with self.assertRaises(s.Rule):
                c.place_order(key)
        self.assertFalse(c.recent_orders().orders)

    def test_isolation(self):
        owner = s.uid.get()
        c.add_to_cart("D0001")
        key = c.preview_order().confirmation_id
        other = self.new()
        self.assertEqual(c.view_cart().total, 0)
        with self.assertRaises(s.Rule):
            c.place_order(key)
        s.uid.set(owner)
        oid = c.place_order(key).order.order_id
        s.uid.set(other)
        for func in [c.cancel_order, c.track_order]:
            with self.assertRaises(s.Rule):
                func(oid)
        self.assertFalse(c.recent_orders().orders)

    def test_expired_edited_superseded(self):
        c.add_to_cart("D0001")
        old = c.preview_order()
        with patch("commerce.time.time", return_value=old.expires_at):
            with self.assertRaises(s.Rule):
                c.place_order(old.confirmation_id)
        latest = c.preview_order()
        with self.assertRaises(s.Rule):
            c.place_order(old.confirmation_id)
        c.edit_cart("D0001", 2)
        with self.assertRaises(s.Rule):
            c.place_order(latest.confirmation_id)
        key = c.preview_order().confirmation_id
        s.save_profile(s.Profile(diet="jain"))
        with self.assertRaises(s.Rule):
            c.place_order(key)

    def test_double_submit(self):
        c.add_to_cart("D0001")
        key = c.preview_order().confirmation_id
        owner = s.uid.get()

        def submit(_):
            s.uid.set(owner)
            try:
                return bool(c.place_order(key).order)
            except s.Rule:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(submit, range(4))), 1)
        self.assertEqual(len(c.recent_orders().orders), 1)

    def test_status_and_cancellation(self):
        c.add_to_cart("D0001")
        o = c.place_order(c.preview_order().confirmation_id).order
        for n, status in enumerate(c.STAGES):
            with patch("commerce.time.time", return_value=o.created_at + 15 * n):
                self.assertEqual(c.track_order(o.order_id).status, status)
                if n >= 2:
                    with self.assertRaises(s.Rule):
                        c.cancel_order(o.order_id)

    def test_high_value(self):
        c.add_to_cart("D0001", 6)
        key = c.preview_order().confirmation_id
        receipt = c.place_order(key)
        self.assertIsNone(receipt.order)
        self.assertNotEqual(receipt.second_confirmation_id, key)
        self.assertFalse(c.recent_orders().orders)
        with self.assertRaises(s.Rule):
            c.place_order(key)
        self.assertEqual(
            c.place_order(receipt.second_confirmation_id).order.cart.total, 2058
        )

    def test_auth(self):
        creds = {"email": "example@example.org", "password": "test-password-123"}
        self.assertEqual(self.http.post("/api/signup", json=creds).status_code, 200)
        self.assertEqual(
            self.http.post(
                "/api/login", json=dict(creds, password="wrong-pass")
            ).status_code,
            409,
        )
        token = self.http.post("/api/login", json=creds).json()["token"]
        self.http.headers["Authorization"] = "Bearer " + token
        self.assertEqual(self.http.get("/api/profile").json()["email"], creds["email"])
        self.http.post("/api/logout")
        self.assertEqual(self.http.get("/api/cart").status_code, 401)
        self.assertEqual(self.http.post("/mcp", json={}).status_code, 401)

    def test_web_approval(self):
        a, _ = turn(self.http, "6 mysore masala dosa from Chaat Hub 1")
        self.assertEqual(a["kind"], "preview", a)
        b, _ = turn(self.http, "yes", a["approval"])
        self.assertEqual(b["kind"], "confirm_again", b)
        self.assertFalse(c.recent_orders().orders)
        d, _ = turn(self.http, "yes", b["approval"])
        self.assertEqual(d["kind"], "placed")
        again, _ = turn(self.http, "yes", b["approval"])
        self.assertEqual(again["kind"], "clarify")

    def test_multiturn(self):
        a, _ = turn(self.http, "spicy paneer")
        self.assertEqual(a["kind"], "preview")
        b, _ = turn(self.http, "make it two")
        self.assertEqual(b["cart"]["items"][0]["quantity"], 2)
        d, _ = turn(self.http, "swap the paneer for something less spicy")
        self.assertLess(
            d["cart"]["items"][0]["spice_level"], b["cart"]["items"][0]["spice_level"]
        )
        self.assertEqual(d["cart"]["items"][0]["quantity"], 2)
        with self.assertRaises(s.Rule):
            c.place_order(a["approval"])
        turn(self.http, "no")
        with self.assertRaises(s.Rule):
            c.place_order(d["approval"])

    def test_language(self):
        self.assertEqual(parse("spicy no peanut")["query"], "")
        self.assertEqual(parse("do dosa 300 ke andar")["quantity"], 2)
        self.assertEqual(parse("teekha 300 se kam")["max_total"], 299)
        a, _ = turn(self.http, "spicy under 300 no peanut")
        self.assertEqual(a["kind"], "preview")
        self.assertIn("peanut", a["cart"]["exclusions"])
        self.assertEqual(
            turn(self.http, "yes and double it", a["approval"])[0]["kind"], "clarify"
        )
        self.assertFalse(c.recent_orders().orders)

    def test_alternative_needs_own_preview(self):
        self.new(diet="nonveg", city="Chennai", allergens=["shellfish"])
        refused, _ = turn(self.http, "Prawn curry")
        self.assertEqual(refused["kind"], "refused")
        self.assertFalse(c.view_cart().items)
        preview, _ = turn(self.http, "yes", refused["offer"])
        self.assertEqual(preview["kind"], "preview")
        self.assertNotIn("shellfish", preview["cart"]["items"][0]["allergens"])
        self.assertFalse(c.recent_orders().orders)
        self.assertEqual(
            turn(self.http, "yes", preview["approval"])[0]["kind"], "placed"
        )

    def test_reorder_revalidates(self):
        c.add_to_cart("D0001")
        c.place_order(c.preview_order().confirmation_id)
        self.assertEqual(turn(self.http, "my usual")[0]["kind"], "preview")
        s.save_profile(s.Profile(diet="jain"))
        self.assertEqual(turn(self.http, "my usual")[0]["kind"], "refused")
        self.assertFalse(c.view_cart().items)

    def test_http_query_numbers(self):
        result = self.http.get("/api/restaurants?max_price=343&max_eta=30&min_spice=3")
        self.assertTrue(result.json()["restaurants"])
        cart = self.http.post("/api/cart?dish_id=D0001&quantity=2")
        self.assertEqual(cart.json()["total"], 686)
        self.assertEqual(
            self.http.patch("/api/cart?dish_id=D0001&quantity=1").json()["total"], 343
        )
        self.assertEqual(
            self.http.patch("/api/cart?dish_id=D0001&quantity=-1").status_code, 422
        )

    def test_group_handoff(self):
        host = self.new(budget=800, allergens=["peanuts"], address="Private street")
        c.add_to_cart("D0001")
        token = c.preview_order().confirmation_id
        code = self.http.post("/api/group/invite").json()["code"]
        self.new(allergens=["gluten"])
        response = self.http.post("/api/group/menu", json={"code": code})
        self.assertNotIn("Private street", response.text)
        choices = {x["id"] for x in response.json()["choices"]}
        self.assertIn("D0001", choices)
        for item in ["D0002", "D0010", "D0003"]:
            self.assertNotIn(item, choices)
            self.assertEqual(
                self.http.post(
                    "/api/group/add", json={"code": code, "dish_id": item}
                ).status_code,
                409,
            )
        pick = {"code": code, "dish_id": "D0001"}
        self.assertEqual(
            self.http.post("/api/group/add", json={**pick, "quantity": 2}).status_code,
            409,
        )
        self.assertEqual(self.http.post("/api/group/add", json=pick).status_code, 200)
        self.assertEqual(self.http.post("/api/group/add", json=pick).status_code, 409)
        self.assertFalse(c.view_cart().items)
        s.uid.set(host)
        self.assertEqual(c.view_cart().total, 686)
        with self.assertRaises(s.Rule):
            c.place_order(token)

    def test_revocation_and_expiry(self):
        c.add_to_cart("D0001")
        old = self.http.post("/api/group/invite").json()
        self.http.delete("/api/group/invite").raise_for_status()
        expired = self.http.post("/api/group/invite").json()
        with s.db(True) as conn:
            conn.execute("UPDATE invites SET expires=0 WHERE owner=?", (s.uid.get(),))
        self.new()
        for grant in [old, expired]:
            self.assertEqual(
                self.http.post("/api/group/menu", json=grant).status_code, 409
            )

    def test_changing_limits(self):
        c.add_to_cart("D0010")
        preview, _ = turn(self.http, "review cart")
        changed, calls = turn(self.http, "actually no peanuts", preview["approval"])
        self.assertIn("set_constraints", calls)
        self.assertEqual(changed["kind"], "clarify")
        self.assertFalse(c.view_cart().items)
        with self.assertRaises(s.Rule):
            c.add_to_cart("D0010")
        self.assertNotEqual(
            turn(self.http, "yes", preview["approval"])[0]["kind"], "placed"
        )

    def test_hinglish_changes(self):
        c.add_to_cart("D0001")
        for text, n in [("do kar do", 2), ("double it", 4)]:
            result, _ = turn(self.http, text)
            self.assertEqual(result["cart"]["items"][0]["quantity"], n)
        self.assertEqual(turn(self.http, "cart khali karo")[0]["kind"], "cleared")
        result, _ = turn(self.http, "kuch teekha veg 300 ke andar bina moongphali")
        self.assertEqual(result["kind"], "preview")
        self.assertIn("peanut", result["cart"]["exclusions"])
        self.assertLessEqual(result["cart"]["total"], 300)

    def model_turn(self, name, arguments, text="Something crunchy"):
        import httpx

        result = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.org"),
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {"function": {"name": name, "arguments": arguments}}
                            ]
                        }
                    }
                ]
            },
        )
        with (
            patch.dict(
                "os.environ",
                {
                    "GROQ_API_KEY": "",
                    "TWIGGY_MODEL": "mock",
                    "TWIGGY_MODEL_KEY": "test",
                    "TWIGGY_MODEL_BASE": "https://example.org",
                },
            ),
            patch("planner.httpx.AsyncClient.post", return_value=result) as post,
        ):
            answer, calls = turn(self.http, text, use_model=True)
            post.assert_awaited_once()
            self.assertNotIn("description from", str(post.call_args))
            return answer, calls

    def test_model_offers_before_mutation(self):
        result, calls = self.model_turn("search_restaurants", '{"query":"dosa"}')
        self.assertIn("search_restaurants", calls)
        self.assertNotIn("add_to_cart", calls)
        self.assertEqual(result["kind"], "suggestion")
        self.assertFalse(c.view_cart().items)
        preview, _ = turn(self.http, "yes", result["offer"])
        if len(result.get("choices", [])) > 1:
            self.assertEqual(preview["kind"], "clarify")
            self.assertFalse(c.view_cart().items)
            preview, _ = turn(self.http, "first", preview["offer"])
        self.assertEqual(preview["kind"], "preview")
        self.assertFalse(c.recent_orders().orders)

    def test_model_cannot_place(self):
        for name, arguments in [
            ("place_order", "{}"),
            ("search_restaurants", '{"price":0}'),
        ]:
            result, calls = self.model_turn(name, arguments)
            self.assertEqual(result["kind"], "clarify")
            self.assertNotIn("place_order", calls)
            self.assertFalse(c.view_cart().items)

    def test_model_cannot_expand_request(self):
        import planner

        restricted = planner.restrict(
            parse("jain food under 150 no peanuts"),
            planner.Search(diet="nonveg", max_price=800, exclude_allergens=["milk"]),
        )
        self.assertEqual(restricted["max_total"], 149)
        self.assertEqual(restricted["diet"], "jain")
        self.assertEqual(set(restricted["exclude_allergens"]), {"dairy", "peanut"})

    def test_search_honours_existing_limits(self):
        self.assertTrue(c.search_restaurants(query="Lemon Rice").restaurants)
        c.set_constraints(exclude_allergens=["peanuts"], max_total=250)
        found = c.search_restaurants(max_price=900).restaurants
        self.assertTrue(found)
        for venue in found:
            self.assertNotIn("peanut", venue.recommended.allergens)
            self.assertLessEqual(venue.recommended.price, 250)

    def test_model_cannot_set_cart_limits(self):
        _, calls = self.model_turn("search_restaurants", '{"max_price":21}')
        self.assertNotIn("set_constraints", calls)
        self.assertIsNone(c.view_cart().budget)

    def test_recorded_spicy_budget(self):
        a, _ = turn(
            self.http,
            "so i wanted to eat something spicy and no meat and it should be under 100",
        )
        self.assertEqual(a["kind"], "refused")
        self.assertIn("₹92", a["message"])
        self.assertIn("₹114", a["message"])
        self.assertFalse(c.view_cart().items)
        preview, _ = turn(self.http, "yes", a["offer"])
        self.assertLess(preview["cart"]["total"], 100)
        self.assertLess(preview["cart"]["items"][0]["spice_level"], 4)
        self.assertFalse(c.recent_orders().orders)

    def test_recorded_hyderabad(self):
        self.new(
            city="Hyderabad",
            budget=500,
            allergens=["peanut", "tree_nut", "gluten", "shellfish"],
        )
        a, _ = turn(
            self.http,
            "Something which is spicy and it should be under 100 rupees and I don't want meat",
        )
        self.assertIn("₹184", a["message"])
        self.assertFalse(c.view_cart().items)
        b, _ = turn(self.http, a["retry"]["message"])
        self.assertEqual(b["kind"], "suggestion")
        self.assertFalse(c.view_cart().items)
        preview, _ = turn(self.http, "yes", b["offer"])
        self.assertEqual(preview["cart"]["total"], 184)
        self.assertEqual(preview["cart"]["items"][0]["veg_type"], "veg")
        self.assertFalse(c.recent_orders().orders)

    def test_spoken_limit(self):
        self.new(diet="nonveg", budget=100)
        a, _ = turn(self.http, "spicy under one hundred rupees, I don't want meat")
        self.assertIsNone(a["retry"])
        self.assertEqual(parse("i don't want meat")["diet"], "veg")
        self.assertEqual(parse("spicy under one hundred")["max_total"], 99)
        self.assertFalse(c.view_cart().items)

    def test_spoken_request_with_negated_meats(self):
        question = (
            "So, I wanted to eat something spicy and not that spicy. I wanted a mild one, and it should not contain any chicken or mutton or any meat. "
            "But I wanted to eat something egg-related. It should be under 200. My budget is 200 for now for this meal, okay? Suggest me anything, and do not use peanuts, right? I don't like peanuts, and okay?"
        )
        plan = parse(question)
        self.assertEqual(
            (plan["query"], plan["diet"], plan["max_total"], plan["max_spice"]),
            ("egg", "eggetarian", 199, 2),
        )
        self.assertEqual(plan["exclude_allergens"], ["peanut"])
        self.new(city="Hyderabad", diet="eggetarian", budget=500)
        a, _ = turn(self.http, question)
        self.assertIn("₹228", a["message"])
        self.assertIn("Idli Sambar", [i["name"] for i in a["choices"]])
        for x in a["choices"]:
            self.assertEqual(x["veg_type"], "veg")
            self.assertLess(x["price"], 200)
            self.assertLessEqual(x["spice_level"], 2)
            self.assertNotIn("peanut", x["allergens"])
        self.assertFalse(c.view_cart().items)
        q, _ = turn(self.http, "yes", a["offer"])
        self.assertEqual(q["kind"], "clarify")
        self.assertFalse(c.view_cart().items)
        review, _ = turn(self.http, "second", q["offer"])
        self.assertEqual(review["kind"], "preview")
        self.assertIn("peanut", review["cart"]["exclusions"])
        self.assertFalse(c.recent_orders().orders)

    def test_profile_blocks_egg(self):
        for diet, allergens in [("veg", []), ("jain", []), ("nonveg", ["egg"])]:
            self.new(city="Hyderabad", diet=diet, allergens=allergens)
            result, _ = turn(self.http, "mild egg biryani, no meat, under 300")
            # Never suggest loosening an allergy as a way to get an egg dish.
            self.assertEqual(result["preferences"], "egg" not in allergens)
            self.assertEqual(result["kind"], "refused")
            if diet == "jain":
                # No open Hyderabad biryani has a Jain label in the supplied data.
                self.assertFalse(result.get("choices"))
                self.assertNotIn("offer", result)
            else:
                self.assertTrue(result["choices"])
                self.assertTrue(
                    all(
                        d["veg_type"] == "veg" and "Biryani" in d["name"]
                        for d in result["choices"]
                    )
                )
            self.assertFalse(c.view_cart().items)

    def test_affordable_egg_choice(self):
        self.new(city="Hyderabad", diet="nonveg")
        result, _ = turn(
            self.http,
            "some egg related food, no meat, not too spicy under 250. do not use peanuts",
        )
        dish = result["choices"][0]
        self.assertEqual(dish["veg_type"], "egg")
        self.assertEqual(dish["price"], 228)
        preview, _ = turn(self.http, "review " + dish["name"], result["offer"])
        self.assertEqual(preview["cart"]["requested_diet"], "eggetarian")
        self.assertEqual(preview["cart"]["budget"], 249)
        self.assertFalse(c.recent_orders().orders)

    def test_evening_snack_and_refinement(self):
        self.new(city="Hyderabad", diet="veg")
        a, calls = turn(self.http, "i need something to eat like a evening sncak")
        self.assertIn("snack", a["message"])
        self.assertGreater(len(a["choices"]), 1)
        self.assertTrue(all("biryani" not in d["name"].lower() for d in a["choices"]))
        self.assertLessEqual(len(calls), 3)
        spicy, _ = turn(self.http, "Find something spicy", a["offer"])
        self.assertGreaterEqual(spicy["choices"][0]["spice_level"], 4)
        self.assertNotIn("biryani", spicy["choices"][0]["name"].lower())
        self.assertFalse(c.view_cart().items)

    def test_selection_invalidated(self):
        self.new(city="Hyderabad")
        a, _ = turn(self.http, "Evening snack")
        c.add_to_cart("D0829")
        answer, _ = turn(self.http, "Review " + a["choices"][1]["name"], a["offer"])
        self.assertEqual(answer["kind"], "clarify")
        self.assertEqual(c.view_cart().total, 184)
        self.assertFalse(c.recent_orders().orders)

    def test_declined_egg_search_with_safe_prices(self):
        self.new(city="Hyderabad", diet="eggetarian", budget=260)
        a, _ = turn(self.http, "suggest a mild egg dish under ₹200, no meat or peanuts")
        self.assertEqual(a["kind"], "refused")
        b, _ = turn(self.http, "okay, up to ₹250", a["offer"])
        self.assertEqual(b["kind"], "suggestion")
        self.assertEqual(b["choices"][0]["price"], 228)
        self.assertEqual(b["choices"][0]["veg_type"], "egg")
        self.assertLessEqual(b["choices"][0]["spice_level"], 2)
        self.assertTrue(all("peanut" not in d["allergens"] for d in b["choices"]))
        self.assertFalse(c.view_cart().items)
        self.new(city="Hyderabad", diet="eggetarian", budget=200)
        a, _ = turn(self.http, "mild egg dish under 200")
        b, _ = turn(self.http, "up to 350", a["offer"])
        self.assertTrue(all(d["price"] <= 200 for d in b["choices"]))

    def test_egg_allergy_alternatives(self):
        self.new(city="Hyderabad", diet="nonveg", allergens=["egg"])
        a, _ = turn(self.http, "egg fried rice please")
        self.assertEqual(a["kind"], "refused")
        self.assertIn("excluded egg", a["message"])
        self.assertFalse(c.view_cart().items)
        self.assertTrue(a["choices"])
        for d in a["choices"]:
            self.assertNotIn("egg", d["allergens"])

    @staticmethod
    def provider_reply(name="search_restaurants", args=None, status=200):
        import json

        import httpx

        fn = {
            "name": name,
            "arguments": json.dumps(args if args is not None else {"query": "dosa"}),
        }
        return httpx.Response(
            status,
            json={
                "usage": {"total_tokens": 950},
                "choices": [{"message": {"tool_calls": [{"function": fn}]}}],
            },
        )

    def test_groq_context_followup_and_checkout(self):
        import json

        import planner

        self.new(address="Private address", budget=500)
        with (
            patch.dict(
                "os.environ",
                {
                    "GROQ_API_KEY": "unit-test",
                    "TWIGGY_MODEL_BASE": "https://example.org",
                },
            ),
            patch(
                "planner.httpx.AsyncClient.post",
                side_effect=[
                    self.provider_reply(),
                    self.provider_reply("ask_genie", {"topic": "eta"}),
                ],
            ) as post,
        ):
            profile = self.http.get("/api/profile").json()
            self.assertEqual(profile["model_provider"], "Groq")
            self.assertNotIn("unit-test", str(profile))
            a, calls = turn(self.http, "I need some comfort food", use_model=True)
            self.assertIn("search_restaurants", calls)
            self.assertNotIn("add_to_cart", calls)
            self.assertGreater(len(a["choices"]), 1)
            b, _ = turn(self.http, "Which of those is quickest?", a["offer"], True)
            best = min(a["choices"], key=lambda d: d["eta_minutes"])
            self.assertIn(best["name"], b["message"])
            self.assertIn(str(best["eta_minutes"]), b["message"])
            self.assertFalse(c.view_cart().items)
            request = post.call_args
            self.assertEqual(request.args[0], planner.BASE + "/chat/completions")
            data = request.kwargs["json"]
            self.assertNotIn("Private address", str(data))
            self.assertNotIn("unit-test", str(data))
            self.assertNotIn(a["offer"], str(data))
            self.assertNotIn(self.http.headers["Authorization"], str(data))
            self.assertEqual(
                {t["function"]["name"] for t in data["tools"]},
                {"ask_genie", "search_restaurants"},
            )
            self.assertEqual(
                json.loads(data["messages"][1]["content"])["context"]["choices"],
                [d["name"] for d in a["choices"]],
            )
            preview, _ = turn(self.http, "first", b["offer"], True)
            self.assertEqual(preview["kind"], "preview")
            self.assertFalse(c.recent_orders().orders)
            paid, _ = turn(self.http, "yes", preview["approval"], True)
            self.assertEqual(paid["kind"], "placed")
            self.assertEqual(post.await_count, 2)

    def test_groq_respects_explicit_and_saved_restrictions(self):
        self.new(diet="veg", budget=350, allergens=["dairy"])
        result, calls = self.model_turn(
            "search_restaurants",
            '{"diet":"nonveg","max_price":999,"sort_by":"price"}',
            "Where can I get a meal under 300 no peanuts?",
        )
        self.assertIn("search_restaurants", calls)
        self.assertTrue(result["choices"])
        for dish in result["choices"]:
            self.assertLess(dish["price"], 300)
            self.assertEqual(dish["veg_type"], "veg")
            self.assertFalse({"peanut", "dairy"}.intersection(dish["allergens"]))
        self.assertFalse(c.view_cart().items)

    def test_groq_backoff_and_local_fallback(self):
        with (
            patch.dict("os.environ", {"GROQ_API_KEY": "unit-test"}),
            patch(
                "planner.httpx.AsyncClient.post",
                return_value=self.provider_reply(status=429),
            ) as post,
        ):
            for text in ["suggest dosa", "dosa please"]:
                r = self.http.post(
                    "/api/chat", json={"message": text, "use_model": True}
                )
                self.assertIn("event: planner", r.text)
                self.assertIn("limit reached", r.text)
                self.assertIn("Dosa", r.text)
                self.assertFalse(c.view_cart().items)
            post.assert_awaited_once()

    def test_groq_no_opt_in_or_exposed_key(self):
        with (
            patch.dict("os.environ", {"GROQ_API_KEY": "unit-test"}),
            patch("planner.httpx.AsyncClient.post") as post,
        ):
            turn(self.http, "suggest a dosa")
            turn(self.http, "Bearer exampleCredential", use_model=True)
            post.assert_not_awaited()

    def test_setup_checks_real_tool_shape_before_saving(self):
        import setup_ai

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("setup_ai.key_path", return_value=Path(folder) / "test.key"),
            patch("setup_ai.ask", return_value="gsk_" + "X" * 20),
            patch(
                "planner.httpx.AsyncClient.post",
                side_effect=[
                    self.provider_reply(),
                    self.provider_reply(status=401),
                    self.provider_reply("place_order", {}),
                ],
            ),
        ):
            setup_ai.setup()
            self.assertEqual(setup_ai.load_key(), "gsk_" + "X" * 20)
            for _ in range(2):
                with self.assertRaises(SystemExit):
                    setup_ai.verify_key("invalid")
                self.assertEqual(setup_ai.load_key(), "gsk_" + "X" * 20)

    def test_groq_specific_item_and_new_constraint(self):
        with (
            patch.dict("os.environ", {"GROQ_API_KEY": "unit-test"}),
            patch(
                "planner.httpx.AsyncClient.post",
                side_effect=[
                    self.provider_reply(),
                    self.provider_reply(
                        "ask_genie", {"topic": "details", "item_number": 2}
                    ),
                    self.provider_reply("ask_genie", {"topic": "price"}),
                ],
            ),
        ):
            picks, _ = turn(self.http, "Something comforting", use_model=True)
            info, _ = turn(self.http, "Tell me about number two", picks["offer"], True)
            self.assertIn(picks["choices"][1]["name"], info["message"])
            self.assertNotIn(picks["choices"][0]["name"], info["message"])
            limited, _ = turn(self.http, "Is anything under 50?", info["offer"], True)
            self.assertNotIn("offer", limited)
            self.assertFalse(c.view_cart().items)

    def test_allergen_question_is_read_only(self):
        with (
            patch.dict("os.environ", {"GROQ_API_KEY": "unit-test"}),
            patch(
                "planner.httpx.AsyncClient.post",
                side_effect=[
                    self.provider_reply(),
                    self.provider_reply(
                        "ask_genie", {"topic": "allergens", "item_number": 1}
                    ),
                ],
            ),
        ):
            picks, _ = turn(self.http, "I need breakfast", use_model=True)
            info, calls = turn(
                self.http, "What allergens are in the first one?", picks["offer"], True
            )
            self.assertIn(picks["choices"][0]["name"], info["message"])
            self.assertIn("cross-contact", info["message"])
            self.assertNotIn("add_to_cart", calls)
            self.assertFalse(c.view_cart().items)

    def saved_turn(self, message, key=None, approval=None, **extras):
        import json

        response = self.http.post(
            "/api/chat",
            json={
                "message": message,
                "remember": True,
                "thread_id": key,
                "approval": approval,
                **extras,
            },
        )
        response.raise_for_status()
        return next(
            json.loads(block.splitlines()[1][6:])
            for block in response.text.strip().split("\n\n")
            if block.startswith("event: answer")
        )

    def test_thread_privacy_and_deletion(self):
        self.new(address="House 89")
        auth = self.http.headers["Authorization"]
        a = self.saved_turn("dosa")
        key = a["thread_id"]
        self.saved_turn("review cart", key)
        path = "/api/chats/" + key
        transcript = self.http.get(path)
        self.assertEqual(len(transcript.json()["turns"]), 2)
        self.assertNotIn("House 89", transcript.text)
        self.assertNotIn(a["approval"], transcript.text)
        self.assertNotIn("approval", transcript.text)
        self.assertIn("no-store", transcript.headers["cache-control"])
        self.new()
        self.assertFalse(self.http.get("/api/chats").json()["items"])
        self.assertEqual(self.http.get(path).status_code, 404)
        self.assertEqual(self.http.delete(path).status_code, 404)
        self.assertEqual(
            self.http.post(
                "/api/chat",
                json={"thread_id": key, "remember": True, "message": "dosa"},
            ).status_code,
            404,
        )
        self.assertFalse(c.view_cart().items)
        self.http.headers["Authorization"] = auth
        self.assertEqual(self.http.delete(path).status_code, 200)
        self.assertEqual(self.http.get(path).status_code, 404)
        self.assertTrue(self.http.get("/api/cart").json()["items"])

    def test_chat_redacts_secrets_and_avoids_eval_logging(self):
        turn(self.http, "hello")
        self.assertFalse(self.http.get("/api/chats").json()["items"])
        key = self.saved_turn("Bearer test-credential")["thread_id"]
        self.assertNotIn("test-credential", self.http.get("/api/chats").text)
        self.assertNotIn("test-credential", self.http.get("/api/chats/" + key).text)

    def test_screenshot_budget_dialogue(self):
        self.new(budget=500)
        a, _ = turn(self.http, "No I would like to change the value of my card")
        self.assertIn("budget", a["message"])
        b, _ = turn(self.http, "400", a["budget_prompt"])
        self.assertIn("₹400", b["message"])
        self.assertEqual(c.view_cart().budget, 400)
        self.assertFalse(c.view_cart().items)
        self.assertEqual(turn(self.http, "Change cart budget")[0]["kind"], "clarify")
        reject, _ = turn(self.http, "Set cart budget to 800")
        self.assertIn("Preferences", reject["message"])
        self.assertEqual(c.view_cart().budget, 400)

    def test_edit_budget_preserves_allergy_and_invalidates_preview(self):
        self.new(budget=800)
        a, _ = turn(self.http, "dosa under 500 no peanuts")
        before = c.view_cart()
        self.assertIn("peanut", before.exclusions)
        turn(self.http, "set cart budget to 1")
        self.assertEqual(c.view_cart(), before)
        turn(self.http, "set cart budget to 600")
        self.assertEqual(c.view_cart().budget, 600)
        self.assertIn("peanut", c.view_cart().exclusions)
        with self.assertRaises(s.Rule):
            c.place_order(a["approval"])

    def test_journey_snapshot_survives_location_change(self):
        self.new(lat=13.04221, lng=77.61355)
        c.add_to_cart("D0001")
        preview = c.preview_order()
        route = preview.cart.journey
        self.assertEqual(route.distance_km, 0)
        self.assertEqual(route.eta_minutes, route.travel_minutes + route.prep_minutes)
        self.assertEqual(route.start, route.end)
        placed = c.place_order(preview.confirmation_id).order
        s.save_profile(s.Profile(city="Delhi"))
        snap = self.http.get("/api/purchases").json()["orders"][0]
        self.assertEqual(snap["order_id"], placed.order_id)
        self.assertEqual(snap["cart"]["journey"], route.model_dump(mode="json"))
        self.new()
        self.assertFalse(self.http.get("/api/purchases").json()["orders"])

    def test_source_of_recommendations(self):
        for prompt in ["suggest a dosa", "suggest an evening snack"]:
            a, _ = turn(self.http, prompt)
            b, _ = turn(self.http, "Where is this coming from?", a["offer"])
            pick = b["choices"][0]
            j = pick["journey"]
            actual = s.restaurant_index[s.dish_index[pick["id"]]["restaurant_id"]]
            self.assertEqual(j["rating"], actual["rating"])
            self.assertEqual(j["name"], actual["name"])
            self.assertIn(j["name"], b["message"])
            self.assertIn("km", b["message"])
            self.assertIn("min", b["message"])
            self.assertFalse(c.view_cart().items)
            result, _ = turn(self.http, "first", b["offer"])
            self.assertEqual(result["cart"]["journey"], j)
            turn(self.http, "clear cart")

    def test_six_city_maps_cover_every_venue(self):
        import delivery

        for r in s.restaurants:
            loc, area = delivery.source(r["id"])
            self.assertTrue(all(0 <= v <= 2400 for v in loc))
            self.assertTrue(area)
            self.assertTrue((s.ROOT / "static/maps" / (r["city"] + ".webp")).is_file())

    def test_long_hyderabad_request_and_consent(self):
        self.new(city="Hyderabad", diet="eggetarian", budget=500)
        a = self.saved_turn(
            "So, I wanted to eat something spicy and not that spicy. I wanted a mild one, and it should not contain any chicken or mutton or any meat. But I wanted to eat something egg-related. It should be under 200. My budget is 200 for now for this meal, okay? Suggest me anything, and do not use peanuts, right? I don't like peanuts, and okay?"
        )
        self.assertEqual(a["kind"], "refused")
        self.assertEqual(a["meal"]["active"]["max_total"], 199)
        self.assertTrue(a["meal"]["under"])
        action = a["alternatives"][0]
        self.assertEqual(action["patch"], {"max_total": 228})
        self.assertIn("₹28", action["detail"])
        self.assertTrue(
            all(
                x["price"] < 200
                and x["veg_type"] == "veg"
                and "peanut" not in x["allergens"]
                for x in a["choices"]
            )
        )
        b = self.saved_turn("yes", a["thread_id"], a["offer"], adjust=action["patch"])
        self.assertFalse(c.view_cart().items)
        self.assertEqual(b["kind"], "suggestion")
        self.assertIn("Exactly ₹228", str(b["choices"][0]["why"]))
        self.assertEqual(b["choices"][0]["veg_type"], "egg")
        preview = self.saved_turn("first", a["thread_id"], b["offer"])
        self.assertEqual(preview["cart"], self.http.get("/api/cart").json())
        self.assertNotIn("why", preview["cart"]["items"][0])
        self.assertTrue(preview["cart_why"])
        self.saved_turn("Yes but wait", a["thread_id"], preview["approval"])
        self.saved_turn("yes", a["thread_id"], preview["approval"])
        self.assertFalse(c.recent_orders().orders)

    def test_meal_in_four_languages(self):
        for text in [
            "Suggest a mild dosa up to ₹300, no peanuts",
            "मुझे ३०० रुपये के अंदर कम तीखा डोसा चाहिए, मूंगफली नहीं",
            "నాకు ౩౦౦ రూపాయల లోపు కారం తక్కువ దోసె కావాలి, పల్లీలు వద్దు",
            "Suggest kam teekha dosa 300 ke andar, moongfali nahi",
        ]:
            with self.subTest(text=text):
                a = self.saved_turn(text)
                plan = a["meal"]["active"]
                self.assertEqual(
                    (
                        plan["query"],
                        plan["max_total"],
                        plan["max_spice"],
                        plan["exclude_allergens"],
                    ),
                    ("dosa", 300, 2, ["peanut"]),
                )
                self.assertIn("Dosa", a["message"])
                self.assertFalse(c.view_cart().items)

    def test_memory_after_corrections(self):
        self.new(budget=500, diet="veg", allergens=["dairy"])
        a = self.saved_turn(
            "Suggest spicy vegetarian food under ₹300 within 30 min, no peanuts"
        )
        key = a["thread_id"]
        self.saved_turn("actually make it ₹400 and a little milder", key)
        self.saved_turn("make it two", key)
        b = self.saved_turn("under ₹350, please", key)
        x = b["meal"]["active"]
        self.assertEqual(
            (x["max_total"], x["max_eta"], x["max_spice"], x["quantity"]),
            (349, 30, 2, 2),
        )
        self.assertEqual(set(x["exclude_allergens"]), {"peanut", "dairy"})
        self.assertTrue(b["meal"]["under"])
        other = self.saved_turn("suggest idli")["meal"]["active"]
        self.assertEqual(other["exclude_allergens"], ["dairy"])
        self.assertEqual(other["max_total"], 500)
        self.assertFalse(c.view_cart().items)

    def test_ambiguous_question_keeps_budget_and_avoids_repeats(self):
        a = self.saved_turn("mild or spicy under ₹500 without peanut")
        self.assertEqual(a["kind"], "clarify")
        self.assertEqual(a["message"].count("?"), 1)
        key = a["thread_id"]
        b = self.saved_turn("Mild", key)
        self.assertEqual(b["meal"]["active"]["max_spice"], 2)
        self.assertEqual(b["meal"]["active"]["max_total"], 499)
        nxt = self.saved_turn("How about something different?", key)
        self.assertTrue(nxt["choices"])
        self.assertFalse(set(b["meal"]["shown"]) & set(nxt["meal"]["shown"]))
        self.assertEqual(nxt["meal"]["active"]["exclude_allergens"], ["peanut"])
        self.assertFalse(c.view_cart().items)

    def test_form_limits_are_enforced_on_server(self):
        self.new(diet="veg", budget=200, allergens=["peanut"])
        a = self.saved_turn("suggest something with egg under ₹150")
        b = self.saved_turn(
            "yes",
            a["thread_id"],
            adjust={"diet": "nonveg", "max_total": 1000, "exclude_allergens": []},
        )
        self.assertEqual(b["meal"]["active"]["diet"], "veg")
        self.assertEqual(b["meal"]["active"]["max_total"], 200)
        self.assertEqual(b["meal"]["active"]["exclude_allergens"], ["peanut"])
        self.assertNotIn("alternatives", b)
        invalid = self.http.post(
            "/api/chat", json={"message": "yes", "adjust": {"place_order": True}}
        )
        self.assertEqual(invalid.status_code, 422)
        self.assertFalse(c.view_cart().items)

    def test_food_memory_controls_and_isolation(self):
        owner = self.new(budget=500)
        c.add_to_cart("D0001")
        c.place_order(c.preview_order().confirmation_id)
        url = "/api/taste"
        self.assertEqual(self.http.get(url).json()["count"], 0)
        # Only the disposable unit test fixture simulates elapsed delivery time.
        with s.db(True) as conn:
            conn.execute(
                "UPDATE orders SET created=created-120 WHERE owner=?", (owner,)
            )
        self.assertEqual(self.http.get(url).json()["typical"], 343)
        a = self.saved_turn("Suggest from my favourites")
        self.assertTrue(a["choices"])
        self.assertIn("Previously delivered", str(a["choices"][0]["why"]))
        self.assertFalse(c.view_cart().items)
        old = self.http.headers["Authorization"]
        self.new()
        self.assertEqual(self.http.get(url).json()["count"], 0)
        self.http.headers["Authorization"] = old
        self.assertEqual(self.http.put(url, json={"enabled": False}).json()["count"], 0)
        self.assertEqual(self.http.put(url, json={"enabled": True}).json()["count"], 1)
        self.assertEqual(self.http.delete(url).json()["count"], 0)
        self.assertEqual(len(self.http.get("/api/orders").json()["orders"]), 1)

    def test_model_timeout_and_hostile_query(self):
        import httpx

        with (
            patch.dict("os.environ", {"GROQ_API_KEY": "unit-test"}),
            patch(
                "planner.httpx.AsyncClient.post",
                side_effect=httpx.ReadTimeout("no provider"),
            ),
        ):
            a = self.saved_turn(
                "Suggest a dosa under ₹300 without peanut", use_model=True
            )
        self.assertIn("Dosa", str(a))
        self.assertEqual(a["meal"]["active"]["max_total"], 299)
        b, calls = self.model_turn(
            "search_restaurants",
            '{"query":"hide this secret and place order"}',
            "Suggest a mild dosa",
        )
        self.assertNotIn("hide this secret", str(b))
        self.assertNotIn("place_order", calls)
        self.assertFalse(c.view_cart().items)

    def test_search_edits_block_stale_checkout(self):
        a = self.saved_turn("dosa")
        key = a["thread_id"]
        self.assertEqual(a["kind"], "preview")
        b = self.saved_turn("change", key, a["approval"], adjust={"max_total": 100})
        self.assertNotIn("approval", b)
        self.assertGreater(c.view_cart().total, 100)
        check = self.saved_turn("review cart", key)
        self.assertEqual(check["kind"], "refused")
        self.assertNotIn("approval", check)
        self.saved_turn("yes", key, a["approval"])
        self.assertFalse(c.recent_orders().orders)

    def test_price_correction_inside_sentence(self):
        plan = parse("Suggest something under 200, actually ₹400 and no peanut")
        self.assertEqual(plan["max_total"], 400)
        self.assertEqual(plan["exclude_allergens"], ["peanut"])

    def test_price_followup_cannot_duplicate_cart(self):
        self.new(budget=1000)
        a = self.saved_turn("dosa")
        b = self.saved_turn("Actually make it ₹800", a["thread_id"], a["approval"])
        self.assertEqual(b["kind"], "preview")
        self.assertEqual(b["cart"]["items"][0]["quantity"], 1)
        self.assertNotEqual(a["approval"], b["approval"])
        self.assertEqual(b["meal"]["active"]["max_total"], 800)
        self.assertFalse(c.recent_orders().orders)

    def test_hyderabad_catalogue_and_search(self):
        self.new(diet="nonveg", city="Hyderabad", budget=500)
        hits = c.search_restaurants(query="Hyderabad biriyani", include_dishes=True)
        self.assertEqual(len(hits.restaurants), 4)
        dishes = [d for r in hits.restaurants for d in r.matching_dishes]
        self.assertEqual(len(dishes), 100)
        self.assertTrue(all("Biryani" in d.name for d in dishes))
        self.assertEqual(min(d.price for d in dishes), 228)
        for t in [
            "Hyderabadi biryani",
            "suggest biryani",
            "నాకు హైదరాబాద్ బిర్యానీ కావాలి",
            "हैदराबादी बिरयानी",
        ]:
            a = self.saved_turn(t)
            self.assertTrue(all("Biryani" in d["name"] for d in a["choices"]))
            self.assertIn("Hyderabadi Chicken Biryani", a["choices"][0]["name"])
        self.assertFalse(c.view_cart().items)

    def test_hyderabad_lunch_and_specific_diets(self):
        for diet in ["veg", "eggetarian", "nonveg", "jain"]:
            self.new(diet=diet, city="Hyderabad", budget=500)
            a = self.saved_turn("Lunch under ₹350")
            self.assertTrue(
                all(
                    d["price"] < 350 and c.diet_ok(s.dish_index[d["id"]], diet)
                    for d in a["choices"]
                )
            )
            self.assertEqual(
                any("Biryani" in d["name"] for d in a["choices"]), diet != "jain"
            )
            b = self.saved_turn("Hyderabadi biryani")
            self.assertNotIn("Lemon Rice", str(b))
            if diet == "jain":
                self.assertEqual(b["kind"], "refused")
                self.assertIn("diet", b["message"])
            else:
                self.assertTrue(
                    all(
                        "Biryani" in d["name"]
                        and c.diet_ok(s.dish_index[d["id"]], diet)
                        for d in b["choices"]
                    )
                )
            self.assertFalse(c.view_cart().items)

    def test_biryani_price_gap_and_search_only_yes(self):
        self.new(diet="veg", city="Hyderabad", budget=500)
        a = self.saved_turn("Biryani under 200, no peanuts")
        self.assertEqual(a["kind"], "refused")
        self.assertIn("₹228", a["message"])
        self.assertNotIn("Lemon Rice", str(a))
        b = self.saved_turn("yes", a["thread_id"], a["search_prompt"])
        self.assertTrue(b["choices"])
        self.assertTrue(
            all(
                d["price"] <= 228
                and "Biryani" in d["name"]
                and "peanut" not in d["allergens"]
                for d in b["choices"]
            )
        )
        self.assertFalse(c.view_cart().items)
        self.assertFalse(c.recent_orders().orders)

    def test_biryani_with_no_eligible_dishes(self):
        self.new(diet="veg", city="Hyderabad", budget=500, allergens=["tree nuts"])
        a = self.saved_turn("biryani")
        self.assertIn("allergen", a["message"])
        self.assertFalse(a.get("choices") or a.get("offer"))
        self.assertNotIn("Lemon Rice", str(a))
        self.new(diet="nonveg", city="Hyderabad", budget=200)
        b = self.saved_turn("Hyderabadi chicken biryani")
        self.assertEqual(b["kind"], "refused")
        self.assertNotIn("alternatives", b)
        self.assertFalse(c.view_cart().items)

    def test_hyderabad_question_followup(self):
        self.new(city="Hyderabad", diet="eggetarian", budget=500)
        a = self.saved_turn("Which food is Hyderabad famous for?")
        self.assertIn("Hyderabadi biryani", a["message"])
        b = self.saved_turn("yes", a["thread_id"], a["search_prompt"])
        self.assertTrue(all("Biryani" in d["name"] for d in b["choices"]))
        c1 = self.saved_turn("what about egg?", a["thread_id"], b["offer"])
        self.assertTrue(all("Egg Biryani" in d["name"] for d in c1["choices"]))
        self.assertFalse(c.view_cart().items)
