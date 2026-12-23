"""Ask before widening a search. Pricing and eligibility come from commerce."""

import ai_menu
import planner
from commerce import cap
from recommendations import SNACKS, base_name, save_offer
from store import restaurant_index

BUTTON = "Show alternatives"


async def propose(call, answer, plan, state, profile, cart, revision, qty, limit):
    """Only used for an empty cart and a missing biryani or dessert."""
    dessert = plan["cuisine"] == "desserts"
    words = plan["query"].split()
    ingredient = next(
        (x for x in ("chicken", "paneer", "mutton", "egg") if x in words), None
    )
    venues = [
        r
        for r in restaurant_index.values()
        if r["city"] == profile.city and r["is_open"]
    ]
    if dessert and not any(r["cuisine"] == "Desserts" for r in venues):
        answer["message"] = (
            f"I checked {len(venues)} open restaurants in {profile.city}. None has a dessert menu in our catalogue."
        )
    if answer.get("alternatives"):
        return answer
    # Read all compatible local options, including prices for diagnosing a
    # budget gap. Only show items within the complete per-meal limit.
    broad = dict(plan, query="", cuisine=None)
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
            unit = min(d["price"] for d in pool)
            if qty > 1:
                state["awaiting_quantity"] = True
                answer["message"] += (
                    f" Your budget allows ₹{limit // qty} per person. Even the cheapest dish matching your other filters costs ₹{unit} each, or ₹{unit * qty} for {qty}. Your total limit is ₹{limit}. How many servings should I search for instead?"
                )
            else:
                answer["message"] += (
                    f" You asked for {boundary}. The cheapest item matching your other filters costs ₹{unit}. You can edit your meal to try a different search."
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
        candidates = [
            d
            for d in eligible
            if base_name(d) in SNACKS and base_name(d) != "peanut chikki"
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
    answer["message"] += f" {names[0]} starts at ₹{first['price'] * qty}{other}."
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
    )
    return picks or dict(
        kind="refused",
        message="Those alternatives are no longer available within your limits. Your cart is unchanged.",
    )
