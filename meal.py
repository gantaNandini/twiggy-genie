"""Conversation state contains search criteria, never permissions or a stored cart."""

import re
from typing import Literal

from pydantic import Field

import commerce as c
import dish_search
import planner
import taste
from recommendations import SNACKS, base_name
from store import Diet, Rule, Schema, dish_index, normalize, restaurant_index

RANK = [None, "nonveg", "eggetarian", "veg", "jain"]
NAMES = {
    "veg": "Vegetarian",
    "nonveg": "All diets",
    "jain": "Jain",
    "eggetarian": "Eggetarian",
}
SPICE = {"any": (0, 5), "mild": (0, 2), "medium": (2, 3), "spicy": (4, 5)}


class Adjust(Schema):
    max_total: int | None = Field(default=None, ge=1, le=100000, strict=True)
    max_eta: int | None = Field(default=None, ge=1, le=600, strict=True)
    quantity: int = Field(default=1, ge=1, le=50, strict=True)
    spice: Literal["mild", "medium", "spicy", "any"] = "any"
    diet: Diet | None = None
    exclude_allergens: list[str] = Field(default_factory=list, max_length=12)
    focus: Literal["same", "any", "vegetarian"] = "same"
    min_rating: float = Field(default=0, ge=0, le=5)


def leaving(text, current, earlier):
    """Whether the user turned down a dish, or asked for something new."""
    said = text.replace("briyani", "biryani")
    dishes = {(q or "").lower() for q in (current, earlier, "biryani") if q}
    rejected = any(
        re.search(
            rf"\b(?:not|no|dont want|don t want|don['’]t want)\s+(?:a |the |any )?{re.escape(d)}\b",
            said,
        )
        for d in dishes
    )
    moved_on = rejected or bool(
        re.search(
            r"\b(?:(?:something|anything) (?:spicy|mild|light|sweet|to eat)|(?:a|full) meal)\b",
            said,
        )
    )
    return rejected, moved_on


def forget_dish(plan, prior, text):
    """A model reply must not bring back a dish the user has moved on from."""
    earlier = (prior["plan"].get("query") or "") if prior else ""
    rejected, moved_on = leaving(text, plan["query"], earlier)
    if rejected or (moved_on and plan["query"] == earlier and earlier not in text):
        plan["query"] = ""
    return plan


def merge(plan, prior, text, snack, adjust):
    """Only user input can replace an explicit soft filter. Exclusions accumulate."""
    if adjust:
        if not prior:
            raise Rule("Start a new search before editing a meal.")
        plan.update(prior["plan"])
        for k in adjust.model_fields_set - {"spice", "focus", "exclude_allergens"}:
            plan[k] = getattr(adjust, k)
        if "spice" in adjust.model_fields_set:
            plan["min_spice"], plan["max_spice"] = SPICE[adjust.spice]
        plan["exclude_allergens"] = normalize(
            plan["exclude_allergens"] + adjust.exclude_allergens
        )
        if adjust.focus != "same":
            plan.update(query="", cuisine=None, restaurant=None)
            if adjust.focus == "vegetarian":
                plan["diet"] = max(["veg", prior["plan"]["diet"]], key=RANK.index)
        return plan, prior["snack"] and adjust.focus == "same"
    if not prior:
        return plan, snack
    before = prior["plan"]
    plan["exclude_allergens"] = normalize(
        before["exclude_allergens"] + plan["exclude_allergens"]
    )
    plan["diet"] = max([before["diet"], plan["diet"]], key=RANK.index)
    rejected, moved_on = leaving(text, plan.get("query"), before.get("query"))
    if rejected:
        plan.update(query="", cuisine=None, restaurant=None)
    if (
        not plan["query"]
        and not plan["cuisine"]
        and not snack
        and not re.search(
            r"\b(anything else|something else|other dishes|different dish|anything different|something different|other options)\b",
            text,
        )
    ):
        for k in ("query", "cuisine", "restaurant"):
            if not (moved_on and k == "query") and not rejected:
                plan[k] = plan.get(k) or before.get(k)
        snack = prior["snack"]
    if not re.search(
        r"\b(spicy|hot|teekha|teekhi|tikha|masaledar|mild|milder|medium|light|low spice|no spice|any spice)\b",
        text,
    ):
        # An earlier "spicy" or "mild" does not describe a dessert.
        def sweet(x):
            return x.get("cuisine") == "desserts" or "dessert" in (x.get("query") or "").split()

        if not sweet(plan) or sweet(before):
            for name in ("min_spice", "max_spice"):
                plan[name] = before[name]
    if plan["max_total"] is None:
        plan["max_total"] = before.get("max_total")
    if plan["max_eta"] is None:
        plan["max_eta"] = before.get("max_eta")
    if not plan["min_rating"]:
        plan["min_rating"] = before["min_rating"]
    if plan["quantity"] == 1 and not re.search(
        r"\b(one serving|just one|make it (?:1|one)|for one|only one|one portion)\b",
        text,
    ):
        plan["quantity"] = before["quantity"]
    return plan, snack


def previous(packet):
    if not packet.get("picks") or not packet.get("search"):
        return {}
    return {
        "snack": packet.get("snack", False),
        "plan": dict(
            packet["search"],
            quantity=packet["args"]["quantity"],
            restaurant=None,
            max_total=packet["args"]["max_total"],
        ),
    }


def capture(state, plan, snack, text, adjust, prior):
    exclusive = bool(
        re.search(
            r"\b(?:under|below|less than)\s*(?:₹|rs\.?)?\s*\d+\b(?!\s*min)|\d+\s*se kam",
            text,
        )
    )
    if (
        prior
        and prior["plan"].get("max_total") == plan["max_total"]
        and not (adjust and "max_total" in adjust.model_fields_set)
        and not re.search(r"\b(?:budget|up to|within|max)\b", text)
    ):
        exclusive = prior.get("exclusive", False)
    state.clear()
    state.update(plan=plan.copy(), snack=snack, exclusive=exclusive)
    if (adjust and "max_total" in adjust.model_fields_set) or plan["max_total"] is None:
        state["exclusive"] = False


def effective(state, p, cart):
    x = state["plan"].copy()
    x["diet"] = max([p.diet, x["diet"], cart["requested_diet"]], key=RANK.index)
    x["exclude_allergens"] = normalize(
        x["exclude_allergens"] + list(p.allergens) + cart["exclusions"]
    )
    x["max_total"] = c.cap(x["max_total"], cart["budget"], p.budget)
    x["max_eta"] = c.cap(x["max_eta"], cart["eta_limit"])
    return x


def why(d, price, eta, filters, exclusive, alternative=False, learned=None):
    """Compute every factual explanation from real rows and the projected cart total."""
    raw = dish_index[d["id"]]
    restaurant = restaurant_index[raw["restaurant_id"]]
    diet = filters["diet"]
    facts = []
    if c.diet_ok(raw, diet):
        if diet == "jain":
            facts.append("Marked Jain-friendly")
        elif raw["veg_type"] == "veg":
            facts.append("Vegetarian")
        elif raw["veg_type"] == "egg":
            facts.append("Egg dish · no meat listed")
        else:
            facts.append("Non-vegetarian")
    excluded = filters["exclude_allergens"]
    if excluded and not set(raw["allergens"]).intersection(excluded):
        facts.append(
            "No " + ", ".join(x.replace("_", " ") for x in excluded) + " listed"
        )
    limit = filters["max_total"]
    if limit is not None and price <= limit:
        if exclusive:
            facts.append(f"₹{limit + 1 - price} below ₹{limit + 1} · ₹{price} total")
        elif price == limit:
            facts.append(f"Exactly ₹{price} · within budget")
        else:
            facts.append(f"₹{limit - price} left from ₹{limit} · ₹{price} total")
    if filters["max_eta"] is not None and eta <= filters["max_eta"]:
        delta = filters["max_eta"] - eta
        facts.append(
            f"ETA {eta} min · {delta} min inside your limit"
            if delta
            else f"Meets your {eta} min limit"
        )
    else:
        facts.append(
            f"{raw['prep_minutes']} min prep + {d['eta_minutes'] - raw['prep_minutes']} min travel"
        )
    if filters["min_spice"] <= raw["spice_level"] <= filters["max_spice"]:
        facts.append(
            f"Spice {raw['spice_level']}/5"
            + (
                " · within your range"
                if (filters["min_spice"], filters["max_spice"]) != (0, 5)
                else ""
            )
        )
    else:
        facts.append(
            f"Alternative · spice {raw['spice_level']}/5 differs from your request"
        )
    if filters["min_rating"]:
        facts.append(f"Restaurant rated {restaurant['rating']}/5")
    if learned and base_name(d) in learned:
        facts.append("Previously delivered to you")
    if alternative:
        facts.insert(0, "Alternative · the original request was unavailable")
    return facts


def explain(answer, state, p):
    if answer["kind"] in ("placed", "cleared"):
        state.clear()
    if not state.get("plan"):
        return
    cart = c.view_cart().model_dump()
    filters = effective(state, p, cart)
    exclusive = bool(
        state.get("exclusive") and state["plan"]["max_total"] == filters["max_total"]
    )
    state["active"] = filters
    state["under"] = exclusive
    answer["meal"] = state
    if answer.get("cart"):
        actual = answer["cart"]
        answer["cart_why"] = {
            line["id"]: why(
                line, actual["total"], actual["eta_minutes"], filters, exclusive
            )
            for line in actual["items"]
        }
        return
    picks = answer.get("choices", []) or (
        [answer["highlight"]] if answer.get("highlight") else []
    )
    if not picks:
        return
    state["shown"] = [base_name(d) for d in picks]
    learned = (
        {k.casefold() for k, _ in taste.summary()["favourites"]}
        if state.get("personal")
        else None
    )
    kept = [d for d in cart["items"] if d["id"] != state.get("replacing")]
    for d in picks:
        total = sum(x["subtotal"] for x in kept) + d["price"] * answer.get(
            "quantity", 1
        )
        eta = max([d["eta_minutes"]] + [x["eta_minutes"] for x in kept])
        d["why"] = why(
            d, total, eta, filters, exclusive, answer["kind"] == "refused", learned
        )


def natural_sort(text):
    if re.search(
        r"\b(cheapest|cheaper|affordable|least expensive|lowest price|sasta)\b", text
    ):
        return "price"
    if re.search(r"\b(fastest|quickest|sooner|jaldi)\b", text):
        return "eta"
    if re.search(r"\b(highest rated|top rated|best rated)\b", text):
        return "rating"
    return "relevance"


def from_history(plan):
    profile = taste.summary()
    if not profile["enabled"] or not profile["count"]:
        return None
    ordered = list(
        dict.fromkeys(profile["timely"] + [x[0] for x in profile["favourites"]])
    )
    return planner.Search(preferred=ordered[:5], follow_up=True)


async def adjustments(call, answer, state, p, cart):
    """Find concrete feasible changes to one soft filter. Never relax an exclusion or diet."""
    if answer.get("kind") != "refused" or not state.get("plan") or cart["items"]:
        return
    filters = effective(state, p, cart)
    if not (
        filters["query"]
        or filters["cuisine"]
        or state["snack"]
        or filters["max_eta"]
        or filters["min_spice"]
        or filters["max_spice"] < 5
    ):
        return
    qty = filters["quantity"]
    rid = filters["restaurant"]
    result = await call(
        "search_restaurants",
        query=filters["query"],
        cuisine=filters["cuisine"],
        diet=filters["diet"],
        exclude_allergens=filters["exclude_allergens"],
        include_dishes=True,
        min_rating=filters["min_rating"],
    )
    ranked = []
    for venue in result["restaurants"]:
        if rid and venue["id"] != rid:
            continue
        for d in venue["matching_dishes"]:
            if state["snack"] and not filters["query"] and base_name(d) not in SNACKS:
                continue
            if "egg" in filters["query"].split() and d["veg_type"] != "egg":
                continue
            if not dish_search.matches(d, filters["query"].split()):
                continue
            cost = d["price"] * qty
            if cart["budget"] is not None and cost > cart["budget"]:
                continue
            if cart["eta_limit"] is not None and d["eta_minutes"] > cart["eta_limit"]:
                continue
            price = filters["max_total"] is not None and cost > filters["max_total"]
            slow = (
                filters["max_eta"] is not None and d["eta_minutes"] > filters["max_eta"]
            )
            spice = not filters["min_spice"] <= d["spice_level"] <= filters["max_spice"]
            if price + slow + spice != 1:
                continue
            if price:
                diff = cost - filters["max_total"] - int(state.get("exclusive", False))
                reason = (
                    f"₹{diff} above your stated amount"
                    if diff
                    else "Exactly at your strict price boundary"
                )
                ranked.append(
                    (
                        0,
                        cost,
                        d["id"],
                        f"Search up to ₹{cost}",
                        reason,
                        {"max_total": cost},
                    )
                )
            elif slow:
                eta = d["eta_minutes"]
                ranked.append(
                    (
                        1,
                        eta,
                        d["id"],
                        f"Allow {eta} min",
                        f"{eta - filters['max_eta']} min beyond your target",
                        {"max_eta": eta},
                    )
                )
            elif not answer.get("highlight"):
                ranked.append(
                    (
                        2,
                        cost,
                        d["id"],
                        "Try any spice level",
                        f"Spice {d['spice_level']}/5",
                        {"spice": "any"},
                    )
                )
    actions = []
    seen = set()
    for kind, _, key, title, reason, patch in sorted(ranked):
        if kind in seen:
            continue
        seen.add(kind)
        d = dish_index[key]
        actions.append(dict(title=title, detail=f"{d['name']} · {reason}", patch=patch))
    if actions:
        answer["alternatives"] = actions
        answer["retry"] = None


def signal(plan, text, snack):
    return bool(
        snack
        or plan["query"]
        or plan["cuisine"]
        or plan["diet"]
        or plan["exclude_allergens"]
        or plan["max_eta"]
        or plan["max_total"] is not None
        or plan["min_spice"]
        or plan["max_spice"] < 5
        or plan["min_rating"]
        or re.search(
            r"\b(breakfast|lunch|dinner|meal|food|recommend|suggest|khana)\b", text
        )
    )


def ambiguity(text, plan, prior):
    if re.search(
        r"\b(?:mild or spicy|spicy or mild|mild and spicy|spicy and mild)\b", text
    ):
        plan.update(min_spice=0, max_spice=5)
        return dict(
            kind="clarify",
            message="How much heat would you like for this meal?",
            suggestions=["Mild", "Medium spice", "Spicy"],
        )
    if re.search(
        r"\b(?:dosa or idli|idli or dosa|dosa or biryani|biryani or dosa)\b", text
    ):
        options = re.search(r"\b(dosa|idli|biryani) or (dosa|idli|biryani)\b", text)
        plan.update(query="", cuisine=None)
        return dict(
            kind="clarify",
            message="Which dish should I look for first?",
            suggestions=["Suggest " + name for name in options.groups()],
        )
    if text in (
        "i am hungry",
        "i'm hungry",
        "hungry",
        "bhook lagi hai",
        "i’m hungry",
        "i feel hungry",
    ) or re.fullmatch(
        r"(?:i (?:want|need) |give me |suggest |find me )?(?:something|anything)(?: nice| good| tasty| yummy| delicious| to eat)?(?: please)?",
        text,
    ):
        return dict(
            kind="clarify",
            message="Would you prefer a full meal or a quick snack?",
            suggestions=["Suggest a meal", "Suggest an evening snack"],
        )
    return None


async def biryani_gap(call, plan, state, profile, cart, rid, qty, limit, remaining):
    """Explain the limiting condition without offering an unrelated dish."""
    words = plan["query"].split()
    wanted = " ".join(words)
    label = wanted.title()
    pool = [
        d
        for d in dish_index.values()
        if (not rid or d["restaurant_id"] == rid)
        and restaurant_index[d["restaurant_id"]]["city"] == profile.city
        and restaurant_index[d["restaurant_id"]]["is_open"]
        and all(w in d["name"].lower().split() for w in words)
    ]
    compatible = [
        d for d in pool if c.diet_ok(d, profile.diet) and c.diet_ok(d, plan["diet"])
    ]
    excluded = set(profile.allergens) | set(plan["exclude_allergens"])
    safe = [d for d in compatible if excluded.isdisjoint(d["allergens"])]
    nearby = f"open {profile.city} menus" if not rid else "that restaurant’s open menu"
    if not pool:
        reason = f"I couldn’t find {label} on {nearby}."
    elif not compatible:
        reason = f"The {label} listings on {nearby} don’t fit your diet."
    elif not safe:
        reason = f"Every {label} that fits your diet on {nearby} lists an allergen you excluded."
    elif (
        limit is not None
        and (total := min(d["price"] for d in safe) * qty + remaining) > limit
    ):
        boundary = (
            f"under ₹{limit + 1}"
            if state.get("exclusive") and state["plan"]["max_total"] == limit
            else f"up to ₹{limit}"
        )
        reason = f"The lowest listed total for {qty} × {label} with your diet and exclusions is ₹{total}. You asked for {boundary}."
    else:
        reason = (
            f"I found {label} on {nearby}, but none match all your current filters."
        )
    response = dict(kind="refused", message=reason)
    await adjustments(call, response, state, profile, cart)
    if response.get("alternatives"):
        change = response["alternatives"][0]
        response["message"] += " Would you like to " + change["title"].lower() + "?"
    elif cart["items"] or rid:
        response["message"] += (
            " Try a different dish or use Edit meal to review the filters."
        )
    return response
