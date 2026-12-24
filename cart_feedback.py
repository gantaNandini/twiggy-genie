"""Explain a blocked review using cart facts. Never create or consume a ticket."""

from commerce import diet_ok
from store import dish_index

DIETS = {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian"}


def reasons(plan, cart):
    if not cart["items"]:
        return []
    issues = []
    cap = plan["max_total"]
    if cap is not None and cart["total"] > cap:
        issues.append(f"₹{cart['total'] - cap} over this meal’s ₹{cap} limit")
    eta = plan["max_eta"]
    if eta is not None and cart["eta_minutes"] > eta:
        issues.append(
            f"Delivery takes {cart['eta_minutes']} min. Your limit is {eta} min"
        )
    for line in cart["items"]:
        raw = dish_index[line["id"]]
        if not diet_ok(raw, plan["diet"]):
            issues.append(f"{line['name']} doesn’t fit your {DIETS[plan['diet']]} diet")
        hits = sorted(set(plan["exclude_allergens"]).intersection(raw["allergens"]))
        if hits:
            issues.append(
                line["name"] + " lists " + ", ".join(x.replace("_", " ") for x in hits)
            )
    return issues


async def blocked(call, plan, cart, issues):
    """Compare whole replacement meals, not extra lines in an already blocked cart."""
    n = plan["quantity"]
    cap = plan["max_total"]
    choices = await call(
        "search_restaurants",
        include_dishes=True,
        diet=plan["diet"],
        exclude_allergens=plan["exclude_allergens"],
        max_price=cap // n if cap is not None else None,
        min_rating=plan.get("min_rating", 0),
        max_eta=plan["max_eta"],
        min_spice=plan["min_spice"],
        max_spice=plan["max_spice"],
    )
    options = []
    for venue in choices["restaurants"]:
        for item in venue["matching_dishes"]:
            options.append(
                dict(
                    name=item["name"],
                    quantity=n,
                    restaurant=venue["name"],
                    total=n * item["price"],
                    minutes=item["eta_minutes"],
                    rating=venue["rating"],
                    allergens=item["allergens"],
                )
            )
    alternatives = []
    seen = set()
    for option in sorted(
        options, key=lambda x: (x["total"], x["minutes"], -x["rating"])
    ):
        name = option["name"].split(" (")[0]
        if name in seen:
            continue
        seen.add(name)
        alternatives.append(option)
        if len(alternatives) == 3:
            break
    return {
        "kind": "refused",
        "message": f"Your cart totals ₹{cart['total']}. "
        + ". ".join(issues)
        + ". I kept your cart unchanged.",
        "conflict": {
            "reasons": issues,
            "total": cart["total"],
            "items": [
                {k: x[k] for k in ("name", "quantity", "subtotal")}
                for x in cart["items"]
            ],
            "alternatives": alternatives,
        },
    }
