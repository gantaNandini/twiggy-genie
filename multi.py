"""Requests that name two foods, such as "paneer and a dessert".

A cart holds one restaurant, so either one open restaurant covers every named
food within the limits, or Genie asks which one to search first.
"""

import re

from commerce import cap

SPLIT = r"\s*(?:,\s*)?\b(?:and also|and|plus|aur|along with)\b\s*|\s*[+&]\s*"
SKIP = re.compile(
    r"^(what|which|do|does|is|are|can i)\b"
    r"|\b(or|swap|replace|instead|remove|delete|cancel|track)\b"
    r"|\b(no|not|without|avoid|exclude|bina)\s+(chicken|paneer|egg|mutton|biryani|dosa|dessert|sweet)"
)


def foods(text, parse):
    """Return one parsed plan per named food. Fewer than two means not our case."""
    if SKIP.search(text):
        return []
    plans = []
    for part in re.split(SPLIT, text):
        if not part:
            continue
        plan = parse(part)
        if plan["query"] or plan["cuisine"]:
            plans.append((part, plan))
    keys = {(p["query"], p["cuisine"]) for _, p in plans}
    return plans if len(plans) == len(keys) >= 2 else []


def label(plan):
    return plan["query"] or ("a dessert" if plan["cuisine"] == "desserts" else plan["cuisine"])


async def find(call, whole, plans, limit):
    """Pick one dish per food from a single restaurant, or return None."""
    found = []
    for _, plan in plans:
        result = await call(
            "search_restaurants",
            query=plan["query"],
            cuisine=plan["cuisine"],
            min_spice=plan["min_spice"],
            max_spice=plan["max_spice"],
            diet=whole["diet"],
            exclude_allergens=whole["exclude_allergens"],
            max_eta=whole["max_eta"],
            include_dishes=True,
        )
        found.append({r["id"]: r for r in result["restaurants"]})
    shared = set(found[0]).intersection(*found[1:])
    for rid in sorted(shared, key=lambda i: (-found[0][i]["rating"], i)):
        picks = []
        for (_, plan), matches in zip(plans, found):
            dishes = [
                d
                for d in matches[rid]["matching_dishes"]
                if d["id"] not in {x["id"] for x, _ in picks}
            ]
            if not dishes:
                break
            cheapest = min(dishes, key=lambda d: (d["price"], -d["rating"]))
            picks.append((cheapest, plan["quantity"]))
        total = sum(d["price"] * q for d, q in picks)
        if len(picks) == len(plans) and total <= cap(limit, 100000):
            return picks
    return None
