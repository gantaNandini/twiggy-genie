"""Ground the model's plan in live MCP results. No generated prices or raw prose."""

import dish_search
from recommendations import base_name, save_offer


def facts(question, cart, packet, revision):
    topic = question.topic
    if topic == "help":
        return {
            "kind": "clarify",
            "message": "I can compare menu items, work within a budget, build a cart and track simulated orders. What would you like to eat?",
        }
    if topic == "unsupported":
        return {
            "kind": "refused",
            "message": "I can check menu labels, prices, delivery estimates and order status. I can’t verify that request from the available data. Can you narrow it down to a dish or a listed preference?",
        }
    if topic == "clarify":
        return {
            "kind": "clarify",
            "message": "What matters most for this meal — a favourite dish, a budget, or how quickly it arrives?",
        }
    picks = packet.get("picks", [])
    items = picks or cart["items"]
    if not items:
        return {
            "kind": "clarify",
            "message": "Which dish or cuisine would you like me to check?",
        }
    qty = packet.get("args", {}).get("quantity", 1)

    def price(x):
        return x.get("subtotal", x["price"] * qty)

    def quickest():
        minutes = min(x["eta_minutes"] for x in items)
        names = [x["name"] for x in items if x["eta_minutes"] == minutes]
        if len(names) == 1:
            return f"The quickest is {names[0]} at about {minutes} minutes."
        return (
            f"There's a tie for quickest at about {minutes} minutes between "
            + ", ".join(names)
            + "."
        )

    if question.item_number:
        if question.item_number > len(items):
            return (
                {
                    "kind": "clarify",
                    "message": "Which of the displayed dishes do you mean?",
                    "choices": picks,
                    "quantity": qty,
                    "offer": save_offer(revision, packet),
                }
                if picks
                else {
                    "kind": "clarify",
                    "message": "Which item in your cart do you mean?",
                }
            )
        items = [items[question.item_number - 1]]
    if topic == "details" or (question.item_number and topic != "allergens"):
        message = " ".join(
            f"{x['name']} costs ₹{price(x)} for {x.get('quantity', qty)} serving(s), with spice {x['spice_level']}/5 and an estimated delivery time of {x['eta_minutes']} minutes."
            for x in items
        )
    elif topic == "price" and not picks:
        message = f"Your {len(items)} cart selection(s) total ₹{cart['total']}."
    elif topic == "eta" and not picks:
        message = f"The current cart estimate is {cart['eta_minutes']} minutes."
    elif topic == "allergens":
        message = (
            " ".join(
                f"{x['name']} lists {', '.join(x['allergens']) or 'no allergens'}."
                for x in items
            )
            + " The menu can’t rule out cross-contact."
        )
    elif topic == "spice":
        mild = min(items, key=lambda x: x["spice_level"])
        message = (
            f"{mild['name']} has the lowest spice level at {mild['spice_level']}/5."
        )
    elif topic == "eta":
        message = quickest()
    else:
        lowest = min(price(x) for x in items)
        names = [x["name"] for x in items if price(x) == lowest]
        message = (
            f"{names[0]} is the lowest priced at ₹{lowest}."
            if len(names) == 1
            else f"The lowest price is ₹{lowest} for " + ", ".join(names) + "."
        )
        if topic == "compare":
            message += " " + quickest()
    answer = {"kind": "info", "message": message}
    if picks:
        answer.update(choices=picks, quantity=qty, offer=save_offer(revision, packet))
    return answer


async def discover(
    call,
    plan,
    suggestion,
    limit,
    qty,
    rid,
    revision,
    profile,
    cart,
    old,
    remaining,
    max_price,
    skip=(),
    local_lunch=False,
    only_names=(),
):
    """Select and rank existing items. An offer can add for review only."""
    filters = {**plan, "max_price": max_price, "include_dishes": True}
    result = await call("search_restaurants", **filters)
    ranked = {name.casefold(): i for i, name in enumerate(suggestion.preferred)}
    lines = []
    for venue in result["restaurants"]:
        if rid and rid != venue["id"]:
            continue
        for d in venue["matching_dishes"]:
            if only_names and base_name(d) not in only_names:
                continue
            if base_name(d) in skip or (old and d["id"] == old["id"]):
                continue
            if not dish_search.matches(d, plan["query"].split()):
                continue
            lines.append(dict(d, venue=venue["name"]))

    def key(d):
        preference = ranked.get(base_name(d), 100)
        sort = {
            "price": d["price"],
            "eta": d["eta_minutes"],
            "rating": -d["rating"],
            "spice": d["spice_level"],
            "relevance": preference,
        }
        return (
            sort[suggestion.sort_by],
            preference,
            -d["rating"],
            d["price"],
            d["eta_minutes"],
        )

    lines.sort(key=key)
    unique = {}
    for d in lines:
        unique.setdefault(base_name(d), d)
    options = list(unique.values())
    # Keep the user's own criteria when a fuzzy model preference has no match.
    if not options:
        return None
    if ranked and not plan["query"]:
        best = [x for x in options if base_name(x) in ranked]
        if not best:
            return None
        options = best
    if local_lunch:
        # Put one eligible biryani on the lunch shortlist and keep the other
        # slots varied. All items have already passed the same MCP filters.
        specials = [x for x in options if "biryani" in base_name(x).split()]
        other = [x for x in options if x not in specials]
        options = specials[:1] + other + specials[1:]
    options = options[:3]
    if old or cart["items"]:
        options = options[:1]
    args = {k: plan[k] for k in ("diet", "max_eta", "exclude_allergens")}
    args.update(quantity=qty, max_total=limit)
    if old:
        args["replace_dish_id"] = old["id"]
    fields = (
        "name",
        "id",
        "spice_level",
        "eta_minutes",
        "price",
        "rating",
        "allergens",
        "venue",
        "veg_type",
    )
    picks = [{k: d[k] for k in fields} for d in options]
    packet = {
        "picks": picks,
        "args": args,
        "search": plan,
        "egg": False,
        "snack": False,
    }
    data = {"kind": "suggestion", "offer": save_offer(revision, packet)}
    if len(picks) == 1:
        d = picks[0]
        action = "Swap and review" if old else "Add and review"
        data["message"] = (
            f"{d['name']} from {d['venue']} takes about {d['eta_minutes']} min. {qty} serving(s) would bring your cart to ₹{d['price'] * qty + remaining}. {action}?"
        )
        # Keep the multi-choice representation for follow-up questions.
        data["choices"] = picks
    else:
        ordering = {
            "price": "lowest price",
            "eta": "shortest delivery time",
            "rating": "highest rating",
            "spice": "lowest spice level",
            "relevance": "best fit",
        }[suggestion.sort_by]
        data.update(
            choices=picks,
            message=f"I found {len(picks)} options in {profile.city}, sorted by {ordering}. Which would you like to review?",
        )
    data["quantity"] = qty
    data["speech"] = (
        data["message"]
        + " "
        + " or ".join(f"{d['name']} for {d['price'] * qty} rupees" for d in picks)
    )
    return data
