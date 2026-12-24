"""Ask before widening a search. Pricing and eligibility come from commerce."""

import ai_menu
import planner
from commerce import cap
from dish_search import belongs
from recommendations import SNACKS, base_name, save_offer
from store import menus, restaurant_index

BUTTON = "Show alternatives"


def cheapest(items):
    return min(
        items, key=lambda d: (d["price"], d["eta_minutes"], -d["rating"], d["id"])
    )


def servings(n):
    return f"{n} serving" + ("s" if n != 1 else "")


async def smaller_portion(call, plan, state, revision, qty, limit, rid, snack):
    """Diagnose an exact dish at a smaller quantity. No silent order edits."""
    if not (plan["query"] or plan["cuisine"] or snack):
        return None
    filters = dict(plan, include_dishes=True, max_price=limit)
    if snack and not plan["query"]:
        filters["dish_category"] = "snack"
    data = await call("search_restaurants", **filters)
    options = [
        d
        for r in data["restaurants"]
        if not rid or rid == r["id"]
        for d in r["matching_dishes"]
        if "egg" not in plan["query"].split() or d["veg_type"] == "egg"
    ]
    if not options:
        return None
    best = cheapest(options)
    price = best["price"]
    count = limit // price
    if count >= qty or count < 1:
        return None
    state["awaiting_quantity"] = True
    name = best["name"]
    patch = {"quantity": count}
    return dict(
        kind="refused",
        message=(
            f"{qty} × {name} would cost at least ₹{price * qty}. "
            f"Your ₹{limit} limit covers up to {servings(count)} at ₹{price} each. "
            f"Shall I show options for {servings(count)}?"
        ),
        alternatives=[
            dict(
                title=f"See {servings(count)}",
                detail=f"{name} · ₹{price * count} total",
                patch=patch,
            )
        ],
        search_prompt=save_offer(
            revision, dict(search_only=True, change=patch, meal=state)
        ),
    )


async def propose(call, answer, plan, state, profile, cart, revision, qty, limit):
    """Only used for an empty cart and a missing biryani or dessert."""
    dessert = "dessert" in plan["query"].split()
    words = plan["query"].split()
    ingredient = next(
        (x for x in ("chicken", "paneer", "mutton", "egg") if x in words), None
    )
    venues = [
        r
        for r in restaurant_index.values()
        if r["city"] == profile.city and r["is_open"]
    ]
    if dessert and not any(
        belongs(d, "dessert") for r in venues for d in menus[r["id"]]
    ):
        answer["message"] = (
            f"I checked every dish at {len(venues)} open restaurants in {profile.city} and found no dessert menu items in this catalogue."
        )
    if answer.get("alternatives"):
        return answer
    # Read all compatible local options, including prices for diagnosing a
    # budget gap. Only show items within the complete per-meal limit.
    broad = dict(plan, query="")
    result = await call("search_restaurants", **broad, include_dishes=True)
    pool = [d for v in result["restaurants"] for d in v["matching_dishes"]]
    eligible = [d for d in pool if limit is None or d["price"] * qty <= limit]
    excluded = set(profile.allergens) | set(plan["exclude_allergens"])
    if excluded:
        answer["message"] += (
            " I kept your "
            + ", ".join(x.replace("_", " ") for x in sorted(excluded))
            + " exclusion"
            + ("s" if len(excluded) > 1 else "")
            + "."
        )
    if limit is not None:
        boundary = (
            f"under ₹{limit + 1}"
            if state.get("exclusive") and state["plan"]["max_total"] == limit
            else f"up to ₹{limit}"
        )
        if pool and not eligible:
            item = cheapest(pool)
            unit = item["price"]
            count = limit // unit
            if qty > 1:
                answer["message"] += (
                    f" Your budget allows ₹{limit // qty} per person. The lowest price for any eligible dish is ₹{unit} each, or ₹{unit * qty} for {qty}. Your total limit is ₹{limit}."
                )
            if count:
                state["awaiting_quantity"] = True
                answer["message"] += (
                    f" An alternative is {count} × {item['name'].split(' (')[0]} for ₹{unit * count}."
                    f" Shall I show alternatives for {servings(count)}?"
                )
                affordable = [d for d in pool if d["price"] * count <= limit]
                names = list(
                    dict.fromkeys(
                        [base_name(item)] + [base_name(d) for d in affordable]
                    )
                )[:3]
                answer["suggestions"] = [BUTTON]
                answer["search_prompt"] = save_offer(
                    revision,
                    dict(
                        related=True,
                        filters=broad,
                        quantity=count,
                        limit=limit,
                        names=names,
                        exclusive=state.get("exclusive", False),
                    ),
                )
            else:
                state["review_budget"] = True
                answer["message"] += (
                    f" You asked for {boundary}. Even the lowest-priced alternative is ₹{unit}."
                    " Would you like to review the meal budget?"
                )
            answer["edit_meal"] = True
            return answer
    if not eligible:
        answer["message"] += (
            " I couldn’t find a different item within all your limits. Which preference would you like to review?"
        )
        return answer
    query = ""
    if dessert:
        candidates = [d for d in eligible if belongs(d, "dessert")]
        if candidates:
            query = "dessert"
            label = "other desserts"
        else:
            candidates = [
                d
                for d in eligible
                if base_name(d) in SNACKS and not belongs(d, "dessert")
            ]
            label = "savoury snacks"
    else:
        candidates = [d for d in eligible if "biryani" in base_name(d).split()]
        if candidates:
            query = "biryani"
            label = "other biryanis"
        elif ingredient:
            query = ingredient
            candidates = [d for d in eligible if ingredient in base_name(d).split()]
            label = f"other {ingredient} dishes"
        else:
            label = "other dishes"
    if not candidates:
        answer["message"] += " Which other dish would you like me to check?"
        return answer
    names = {}
    for d in sorted(candidates, key=lambda x: (x["price"], -x["rating"])):
        names.setdefault(base_name(d), d)
    picks = list(names.values())[:3]
    names = [d["name"].split(" (")[0] for d in picks]
    first = picks[0]
    other = f" for {qty} servings" if qty > 1 else ""
    venue = restaurant_index[first["restaurant_id"]]
    answer["message"] += (
        f" An alternative is {names[0]} from {venue['name']} (★ {venue['rating']})"
        f" at ₹{first['price'] * qty}{other}, about {first['eta_minutes']} min."
    )
    answer["message"] += f" Would you like to see {label} within your limits?"
    change = dict(broad, query=query)
    answer["suggestions"] = [BUTTON]
    answer["search_prompt"] = save_offer(
        revision,
        dict(
            related=True,
            filters=change,
            quantity=qty,
            limit=limit,
            names=names,
            exclusive=state.get("exclusive", False),
        ),
    )
    return answer


async def show(call, packet, state, profile, revision):
    """This turn is always read-only. Re-run the same constrained search."""
    cart = await call("view_cart")
    if cart["items"]:
        return dict(
            kind="clarify",
            message="Your cart changed. Which dish should I look for now?",
        )
    filters = packet["filters"]
    qty = packet["quantity"]
    limit = cap(packet["limit"], cart["budget"], profile.budget)
    state.clear()
    state.update(
        plan=dict(filters, quantity=qty, restaurant=None, max_total=limit),
        snack=False,
        exclusive=packet["exclusive"],
    )
    picks = await ai_menu.discover(
        call,
        filters,
        planner.Search(preferred=packet["names"], sort_by="price"),
        limit,
        qty,
        None,
        revision,
        profile,
        cart,
        None,
        0,
        limit // qty if limit is not None else None,
        only_names={n.casefold() for n in packet["names"]},
    )
    return picks or dict(
        kind="refused",
        message="Those alternatives are no longer available within your limits. Your cart is unchanged.",
    )
