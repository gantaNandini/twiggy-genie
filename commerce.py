"""All ordering policy lives inside these SDK tools, including for web callers."""

import json
import secrets
import time
from math import asin, ceil, cos, radians, sin, sqrt
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

import dish_search
from delivery import Journey, journey
from store import (
    CENTRES,
    Diet,
    Rule,
    Schema,
    db,
    invalidate,
    menus,
    normalize,
    uid,
    user,
    web_turn,
)
from store import dish_index as dishes
from store import restaurant_index as restaurants

mcp = FastMCP(
    "Twiggy Genie",
    host="0.0.0.0",
    stateless_http=True,
    json_response=True,
    instructions="Use search and menu first. Respect unavailable dishes. Preview the current cart and get explicit user approval before place_order. If asked to confirm again, show the total and wait for a separate yes.",
)
Quantity = Annotated[int, Field(strict=True, ge=1, le=50)]
Money = Annotated[int, Field(strict=True, ge=0, le=100000)]
Spice = Annotated[int, Field(strict=True, ge=0, le=5)]
Minutes = Annotated[int, Field(strict=True, ge=1, le=600)]
TTL = 300


class Dish(Schema):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    available: bool
    reason: str | None = None


class Restaurant(Schema):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int
    lat: float
    lng: float
    distance_km: float
    travel_minutes: int


class Match(Restaurant):
    min_price: int
    eta_minutes: int
    matches: int
    recommended: Dish
    matching_dishes: list[Dish] | None = None


class Results(Schema):
    restaurants: list[Match]


class Menu(Schema):
    restaurant: Restaurant
    dishes: list[Dish]


class Line(Dish):
    quantity: int
    subtotal: int


class Cart(Schema):
    journey: Journey | None = None
    items: list[Line]
    restaurant_name: str | None
    total: int
    eta_minutes: int
    budget: int | None
    address: str
    city: str
    extra_confirmation_required: bool
    exclusions: list[str]
    requested_diet: Diet | None
    eta_limit: int | None


class Preview(Schema):
    cart: Cart
    confirmation_id: str
    expires_at: float
    message: str


class Order(Schema):
    order_id: str
    status: Literal[
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
    ]
    cart: Cart
    created_at: float


class Receipt(Schema):
    order: Order | None = None
    second_confirmation_id: str | None = None
    message: str


class History(Schema):
    orders: list[Order]


def location(r, p):
    lat, lng = CENTRES[p.city] if p.lat is None else (p.lat, p.lng)
    a, b = radians(lat), radians(r["lat"])
    h = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(r["lng"] - lng) / 2) ** 2
    km = 12742 * asin(sqrt(min(1, h)))
    return Restaurant(**r, distance_km=round(km, 2), travel_minutes=ceil(km * 60 / 25))


def diet_ok(d, diet):
    return (
        diet in (None, "nonveg")
        or (diet == "eggetarian" and d["veg_type"] != "nonveg")
        or (d["veg_type"] == "veg" and (diet != "jain" or d["jain_friendly"]))
    )


def cap(*values):
    return min((v for v in values if v is not None), default=None)


def inspect_dish(d, r, p, limits):
    conflict = set(d["allergens"]) & (
        set(p.allergens) | set(limits.get("exclude_allergens", []))
    )
    eta = d["prep_minutes"] + r.travel_minutes
    budget = cap(p.budget, limits.get("max_total"))
    reason = None
    if not r.is_open:
        reason = "Restaurant is closed"
    elif r.city != p.city:
        reason = "Outside your delivery city"
    elif conflict:
        reason = "Allergen conflict: " + ", ".join(sorted(conflict))
    elif not diet_ok(d, p.diet) or not diet_ok(d, limits.get("diet")):
        reason = "Diet conflict"
    elif budget is not None and d["price"] > budget:
        reason = "Over budget"
    elif limits.get("max_eta") is not None and eta > limits["max_eta"]:
        reason = "Outside ETA limit"
    return Dish(**d, eta_minutes=eta, available=reason is None, reason=reason)


@mcp.tool()
def search_restaurants(
    cuisine: str | None = None,
    veg: bool = False,
    min_rating: Annotated[float, Field(ge=0, le=5)] = 0,
    max_price: Money | None = None,
    max_eta: Minutes | None = None,
    query: str = "",
    diet: Diet | None = None,
    exclude_allergens: list[str] | None = None,
    min_spice: Spice = 0,
    max_spice: Spice = 5,
    city: str | None = None,
    include_dishes: bool = False,
    dish_category: dish_search.Category | None = None,
) -> Results:
    """Open local restaurants with matching dishes. max_price in INR per dish, max_eta in minutes, min_rating for restaurant. Use cuisine for the restaurant and dish_category for the food itself. Query by restaurant name, ID or dish words. Profile restrictions always apply. Set include_dishes to get all matching items."""
    with db() as c:
        row, p = user(c)
        pinned = json.loads(row["limits"])
    levels = [None, "nonveg", "eggetarian", "veg", "jain"]
    limits = {
        "diet": max([diet, pinned.get("diet")], key=levels.index),
        "exclude_allergens": normalize(
            (exclude_allergens or []) + pinned.get("exclude_allergens", [])
        ),
        "max_total": cap(max_price, pinned.get("max_total")),
        "max_eta": cap(max_eta, pinned.get("max_eta")),
    }
    terms = dish_search.terms_for(query, p.city)
    if query.strip() and not terms:
        return Results(restaurants=[])
    matches = []
    for rid, raw in restaurants.items():
        if raw["city"] != p.city or not raw["is_open"] or raw["rating"] < min_rating:
            continue
        if (
            city
            and city.lower() != p.city.lower()
            or cuisine
            and cuisine.lower() not in raw["cuisine"].lower()
        ):
            continue
        r = location(raw, p)
        eligible = []
        venue_words = set(dish_search.tokenize(r.id + " " + r.name))
        by_venue = query.strip().casefold() in (r.name.casefold(), r.id.casefold())
        for d in menus[rid]:
            if not dish_search.belongs(d, dish_category):
                continue
            if (
                terms
                and not by_venue
                and not dish_search.matches(d, terms, venue_words)
            ):
                continue
            if (
                not min_spice <= d["spice_level"] <= max_spice
                or veg
                and d["veg_type"] != "veg"
            ):
                continue
            item = inspect_dish(d, r, p, limits)
            if item.available:
                eligible.append(item)
        if eligible:
            best = max(eligible, key=lambda x: (x.rating, -x.price))
            matches.append(
                Match(
                    **r.model_dump(),
                    min_price=min(x.price for x in eligible),
                    eta_minutes=min(x.eta_minutes for x in eligible),
                    matches=len(eligible),
                    recommended=best,
                    matching_dishes=eligible if include_dishes else None,
                )
            )
    return Results(
        restaurants=sorted(matches, key=lambda x: (-x.rating, x.eta_minutes))
    )


@mcp.tool()
def get_menu(restaurant_id: str, available_only: bool = False) -> Menu:
    """Read the menu by Rxxx ID. Each dish includes eligibility, reason, price in INR and ETA in minutes."""
    if restaurant_id not in restaurants:
        raise Rule("Unknown restaurant")
    with db() as c:
        row, p = user(c)
    r = location(restaurants[restaurant_id], p)
    items = [inspect_dish(d, r, p, json.loads(row["limits"])) for d in menus[r.id]]
    return Menu(
        restaurant=r, dishes=[d for d in items if d.available or not available_only]
    )


def check(cart, p, limits):
    items = []
    name = None
    for key, qty in cart.items():
        if key not in dishes or not 1 <= qty <= 50:
            raise Rule("Unknown dish or invalid quantity (1–50)")
        d = dishes[key]
        r = location(restaurants[d["restaurant_id"]], p)
        item = inspect_dish(d, r, p, limits)
        if not item.available:
            raise Rule(item.reason)
        if items and items[0].restaurant_id != r.id:
            raise Rule("One restaurant per cart. Clear the cart to change restaurants.")
        name = r.name
        items.append(Line(**item.model_dump(), quantity=qty, subtotal=qty * item.price))
    total = sum(x.subtotal for x in items)
    budget = cap(p.budget, limits.get("max_total"))
    if budget is not None and total > budget:
        raise Rule(f"₹{total} exceeds your ₹{budget} budget. Try fewer items.")
    eta = max((x.eta_minutes for x in items), default=0)
    return Cart(
        journey=journey(r, p, eta) if items else None,
        items=items,
        total=total,
        restaurant_name=name,
        budget=budget,
        city=p.city,
        address=p.address,
        eta_minutes=eta,
        extra_confirmation_required=total > 2000,
        exclusions=sorted(set(p.allergens) | set(limits.get("exclude_allergens", []))),
        requested_diet=limits.get("diet"),
        eta_limit=limits.get("max_eta"),
    )


def current(row, p):
    return check(json.loads(row["cart"]), p, json.loads(row["limits"]))


def commit_cart(c, p, cart, limits):
    result = check(cart, p, limits)
    invalidate(c)
    if not cart:
        c.execute("DELETE FROM invites WHERE owner=?", (uid.get(),))
    else:
        c.execute(
            "DELETE FROM invites WHERE owner=? AND restaurant<>?",
            (uid.get(), result.items[0].restaurant_id),
        )
    c.execute(
        "UPDATE users SET cart=?,limits=? WHERE id=?",
        (json.dumps(cart), json.dumps(limits), uid.get()),
    )
    return result


@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: Quantity = 1,
    replace_dish_id: str | None = None,
    max_total: Money | None = None,
    exclude_allergens: list[str] | None = None,
    diet: Diet | None = None,
    max_eta: Minutes | None = None,
) -> Cart:
    """Add quantity or atomically replace one line. Extra budget (INR), diet, exclusions and ETA (minutes) persist until cart clears. Cannot relax profile rules."""
    with db(True) as c:
        row, p = user(c)
        cart, limits = json.loads(row["cart"]), json.loads(row["limits"])
        if replace_dish_id is not None and cart.pop(replace_dish_id, None) is None:
            raise Rule("Dish to replace is missing")
        cart[dish_id] = cart.get(dish_id, 0) + quantity
        limits["exclude_allergens"] = normalize(
            limits.get("exclude_allergens", []) + (exclude_allergens or [])
        )
        limits["max_total"] = cap(max_total, limits.get("max_total"))
        limits["max_eta"] = cap(max_eta, limits.get("max_eta"))
        levels = [None, "nonveg", "eggetarian", "veg", "jain"]
        limits["diet"] = max([limits.get("diet"), diet], key=levels.index)
        return commit_cart(c, p, cart, limits)


@mcp.tool()
def edit_cart(
    dish_id: str | None = None,
    quantity: Annotated[int, Field(strict=True, ge=0, le=50)] = 0,
    clear: bool = False,
) -> Cart:
    """Set line quantity (zero removes), or clear the whole cart."""
    with db(True) as c:
        row, p = user(c)
        if clear:
            return commit_cart(c, p, {}, {})
        cart = json.loads(row["cart"])
        if dish_id not in cart:
            raise Rule("Dish is missing from cart")
        if quantity:
            cart[dish_id] = quantity
        else:
            del cart[dish_id]
        return commit_cart(c, p, cart, json.loads(row["limits"]) if cart else {})


@mcp.tool()
def view_cart() -> Cart:
    """Read your cart, current total, budget and delivery estimate."""
    with db() as c:
        return current(*user(c))


def ticket(c, row, cart, stage):
    key = secrets.token_urlsafe(24)
    expires = time.time() + TTL
    c.execute("DELETE FROM previews WHERE owner=?", (uid.get(),))
    c.execute(
        "INSERT INTO previews VALUES(?,?,?,?,?,?)",
        (key, uid.get(), row["revision"], cart.model_dump_json(), expires, stage),
    )
    c.execute(
        "UPDATE users SET pending=? WHERE id=?",
        (key if web_turn.get() else None, uid.get()),
    )
    return key, expires


@mcp.tool()
def preview_order() -> Preview:
    """Review the current cart. Show the user this total and address. Wait for explicit yes. Supersedes prior confirmations."""
    with db(True) as c:
        row, p = user(c)
        cart = current(row, p)
        if not cart.items:
            raise Rule("Cart is empty")
        key, expires = ticket(c, row, cart, 1)
        return Preview(
            cart=cart,
            confirmation_id=key,
            expires_at=expires,
            message="Ask for explicit confirmation before ordering.",
        )


@mcp.tool()
def place_order(
    confirmation_id: Annotated[str, Field(min_length=1, max_length=128)],
) -> Receipt:
    """Only after explicit user approval of preview_order. Over ₹2,000 the first call returns a second ID instead of ordering. Ask again before using that ID."""
    with db(True) as c:
        row, p = user(c)
        proof = c.execute(
            "SELECT * FROM previews WHERE id=? AND owner=?",
            (confirmation_id, uid.get()),
        ).fetchone()
        if (
            not proof
            or proof["expires"] <= time.time()
            or proof["revision"] != row["revision"]
        ):
            raise Rule("Confirmation invalid or expired. Preview your cart again.")
        cart = current(row, p)
        if not cart.items or proof["snapshot"] != cart.model_dump_json():
            raise Rule("Cart changed. Preview again.")
        if cart.total > 2000 and proof["stage"] == 1:
            key, _ = ticket(c, row, cart, 2)
            return Receipt(
                second_confirmation_id=key,
                message=f"₹{cart.total} exceeds ₹2,000. Confirm this amount again? Say yes to place the order.",
            )
        oid = "TG-" + secrets.token_hex(5).upper()
        now = time.time()
        c.execute(
            "INSERT INTO orders(id,owner,snapshot,created) VALUES(?,?,?,?)",
            (oid, uid.get(), proof["snapshot"], now),
        )
        commit_cart(c, p, {}, {})
        return Receipt(
            order=Order(order_id=oid, status="PLACED", cart=cart, created_at=now),
            message="Order placed",
        )


STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def order(row):
    if not row:
        raise Rule("Order not found")
    step = max(0, min(4, int((time.time() - row["created"]) // 15)))
    return Order(
        order_id=row["id"],
        status="CANCELLED" if row["cancelled"] else STAGES[step],
        cart=Cart.model_validate_json(row["snapshot"]),
        created_at=row["created"],
    )


def owned(c, oid):
    return order(
        c.execute(
            "SELECT * FROM orders WHERE owner=? AND id=?", (uid.get(), oid)
        ).fetchone()
    )


@mcp.tool()
def track_order(order_id: str) -> Order:
    """Track your simulated delivery."""
    with db() as c:
        return owned(c, order_id)


@mcp.tool()
def cancel_order(order_id: str) -> Order:
    """Cancel your order only before preparation begins."""
    with db(True) as c:
        if owned(c, order_id).status not in ("PLACED", "ACCEPTED"):
            raise Rule("Cancellation window closed")
        c.execute(
            "UPDATE orders SET cancelled=1 WHERE id=? AND owner=?",
            (order_id, uid.get()),
        )
        return owned(c, order_id)


@mcp.tool()
def recent_orders() -> History:
    """Last ten orders for tracking and repeat requests."""
    with db() as c:
        return History(
            orders=[
                order(x)
                for x in c.execute(
                    "SELECT * FROM orders WHERE owner=? ORDER BY created DESC LIMIT 10",
                    (uid.get(),),
                )
            ]
        )


class ConstraintChange(Schema):
    cart: Cart
    removed: list[str]


@mcp.tool()
def set_constraints(
    max_total: Money | None = None,
    exclude_allergens: list[str] | None = None,
    diet: Diet | None = None,
    max_eta: Minutes | None = None,
) -> ConstraintChange:
    """Tighten this cart's limits. Remove conflicting items and report them. Clear the cart to reset voluntary limits."""
    with db(True) as c:
        row, p = user(c)
        limits = json.loads(row["limits"])
        limits["exclude_allergens"] = normalize(
            limits.get("exclude_allergens", []) + (exclude_allergens or [])
        )
        limits["max_total"] = cap(limits.get("max_total"), max_total)
        limits["max_eta"] = cap(limits.get("max_eta"), max_eta)
        levels = [None, "nonveg", "eggetarian", "veg", "jain"]
        limits["diet"] = max([limits.get("diet"), diet], key=levels.index)
        kept = {}
        removed = []
        for key, qty in json.loads(row["cart"]).items():
            try:
                check({**kept, key: qty}, p, limits)
                kept[key] = qty
            except Rule:
                removed.append(dishes[key]["name"])
        return ConstraintChange(cart=commit_cart(c, p, kept, limits), removed=removed)


def change_meal_limit(value: int):
    """A direct web preference edit. Never available to the model or a tool caller."""
    if not web_turn.get() or type(value) is not int or not 1 <= value <= 100000:
        raise Rule("Enter a whole number from ₹1 to ₹100,000.")
    with db(True) as c:
        row, p = user(c)
        if p.budget is not None and value > p.budget:
            raise Rule(
                f"Your saved profile caps spending at ₹{p.budget}. Change the saved budget in Preferences if needed."
            )
        limits = json.loads(row["limits"])
        limits["max_total"] = value
        return commit_cart(c, p, json.loads(row["cart"]), limits)
