"""Small, selectable food suggestions. All candidate menus pass through MCP."""

import json
import secrets
import time

from commerce import diet_ok
from store import db, uid

SNACKS = {
    "bhel puri",
    "vada pav",
    "pav bhaji",
    "pani puri",
    "dabeli",
    "medu vada",
    "idli sambar",
    "rava upma",
    "sprouts chaat",
    "peanut chikki",
    "chicken kathi roll",
    "masala dosa",
    "mysore masala dosa",
    "chilli paneer",
    "veg manchurian",
    "quinoa salad",
    "paneer tikka salad",
}


def base_name(d):
    return d["name"].split(" (")[0].casefold()


def save_offer(owner_revision, payload):
    key = secrets.token_urlsafe(24)
    with db(True) as conn:
        conn.execute("DELETE FROM offers WHERE owner=?", (uid.get(),))
        conn.execute(
            "INSERT INTO offers VALUES(?,?,?,?,?)",
            (key, uid.get(), owner_revision, json.dumps(payload), time.time() + 300),
        )
    return key


def choose(text, packet):
    """Match only unambiguous replies, without treating added conditions as consent."""
    candidates = packet["picks"]
    for i, d in enumerate(candidates):
        ordinal = ["first", "second", "third"][i]
        name = d["name"].lower()
        if text in {
            str(i + 1),
            ordinal,
            "the " + ordinal + " one",
            "option " + str(i + 1),
            ordinal + " one",
            "number " + str(i + 1),
            "option " + ["one", "two", "three"][i],
            "i'll take the " + ordinal + " one",
            "i want the " + ordinal + " one",
            "review " + name,
            "add " + name,
            name,
            base_name(d),
        }:
            return d
    if text == "yes" and len(candidates) == 1:
        return candidates[0]
    return None


async def shortlist(call, plan, limit, profile, revision, egg, snack, venue_id, qty):
    ceiling = None if limit is None else limit // qty

    async def read(filters, maximum, category):
        data = await call(
            "search_restaurants", **filters, max_price=maximum, include_dishes=True
        )
        venues = [r for r in data["restaurants"] if not venue_id or r["id"] == venue_id]
        if category == "snack":
            venues = [
                v
                for v in venues
                if v["cuisine"]
                in (
                    "Street Food",
                    "South Indian",
                    "Healthy",
                    "Chinese",
                    "Desserts",
                    "North Indian",
                )
            ]
            venues.sort(key=lambda v: v["cuisine"] != "Street Food")
        found = []
        for r in venues:
            for d in r["matching_dishes"]:
                if category == "snack" and base_name(d) not in SNACKS:
                    continue
                if category == "egg" and d["veg_type"] != "egg":
                    continue
                if category == "veg" and d["veg_type"] != "veg":
                    continue
                if not all(w in base_name(d).split() for w in filters["query"].split()):
                    continue
                if not diet_ok(d, filters["diet"]):
                    continue
                if set(d["allergens"]) & set(filters["exclude_allergens"]):
                    continue
                if not filters["min_spice"] <= d["spice_level"] <= filters["max_spice"]:
                    continue
                if filters["max_eta"] and d["eta_minutes"] > filters["max_eta"]:
                    continue
                if maximum is not None and d["price"] > maximum:
                    continue
                found.append(
                    {
                        k: d[k]
                        for k in (
                            "id",
                            "name",
                            "spice_level",
                            "price",
                            "eta_minutes",
                            "allergens",
                            "veg_type",
                            "rating",
                        )
                    }
                    | {"venue": r["name"]}
                )
        # Prefer distinct dishes to regular/large/combo variants of the same meal.
        found.sort(
            key=lambda d: (d["price"], d["spice_level"], -d["rating"], d["eta_minutes"])
        )
        unique = {}
        for d in found:
            unique.setdefault(base_name(d), d)
        return list(unique.values())[:3]

    reason = ""
    blocked = False
    fallback = False
    if egg:
        blocked = (
            profile.diet in ("veg", "jain")
            or plan["diet"] in ("veg", "jain")
            or "egg" in plan["exclude_allergens"]
        )
        choices = [] if blocked else await read(plan, ceiling, "egg")
        if blocked:
            reason = "I can’t add an egg dish because your diet excludes eggs."
            if "egg" in plan["exclude_allergens"]:
                reason = "I can’t add that dish because you’ve excluded egg. I’ve filtered out every dish that lists it."
            if profile.diet == "veg" and "egg" not in plan["exclude_allergens"]:
                reason = "Your saved diet is Vegetarian, so eggs are excluded. You can choose Eggetarian in Preferences if you eat eggs."
        elif not choices:
            comparison = await read(plan, None, "egg") if ceiling is not None else []
            if comparison:
                d = comparison[0]
                reason = f"The lowest-priced match on our {profile.city} menus is {d['name']} at ₹{d['price'] * qty}. That’s above your limit."
            else:
                reason = f"I couldn’t find an egg dish matching all your preferences on our open {profile.city} menus."
        if not choices:
            fallback = True
            substitute = {
                **plan,
                "query": "biryani" if "biryani" in plan["query"].split() else "",
                "cuisine": None,
                "diet": "jain" if plan["diet"] == "jain" else "veg",
            }
            choices = await read(substitute, ceiling, "veg")
            # Keep a staple when possible, e.g. rice in place of egg fried rice.
            if "rice" in plan["query"].split():
                substitute["query"] = "rice"
                staples = await read(substitute, ceiling, "veg")
                if staples:
                    choices = staples
    else:
        choices = await read(plan, ceiling, "snack")
        if not choices:
            return None
    if not choices:
        return {
            "kind": "refused",
            "message": reason
            + " I couldn’t find a vegetarian backup within those limits either. Would you like to change the search?",
            "preferences": blocked and "egg" not in plan["exclude_allergens"],
        }
    # Carry restrictions into the write. The selection is resolved on the server.
    args = {key: plan[key] for key in ("exclude_allergens", "max_eta", "diet")}
    if fallback and args["diet"] != "jain":
        args["diet"] = "veg"
    args.update(quantity=qty, max_total=limit)
    packet = {
        "picks": choices,
        "args": args,
        "snack": snack,
        "egg": egg,
        "search": plan,
    }
    conditions = []
    if plan["max_spice"] <= 2:
        conditions.append("mild")
    if "peanut" in plan["exclude_allergens"]:
        conditions.append("no peanuts listed")
    if "egg" in plan["exclude_allergens"]:
        conditions.append("no egg listed")
    if limit is not None:
        conditions.append(f"₹{limit} max")
    category = (
        "vegetarian alternatives" if fallback else "egg dishes" if egg else "snacks"
    )
    if len(choices) == 1:
        category = (
            "vegetarian alternative" if fallback else "egg dish" if egg else "snack"
        )
    intro = (
        f"Here are {len(choices)} {category} that fit."
        if len(choices) > 1
        else f"Here’s one {category} that fits."
    )
    if snack and not egg:
        intro = (
            f"Here are my snack picks from open menus in {profile.city}."
            if len(choices) > 1
            else f"Here’s a snack I found in {profile.city}."
        )
    text = (reason + " " if reason else "") + intro
    return {
        "kind": "refused" if fallback else "suggestion",
        "message": text,
        "choices": choices,
        "quantity": qty,
        "preferences": blocked and "egg" not in plan["exclude_allergens"],
        "criteria": conditions,
        "offer": save_offer(revision, packet),
        "speech": text
        + " "
        + " or ".join(f"{d['name']} for {d['price'] * qty} rupees" for d in choices)
        + ". Which would you like to review?",
    }
