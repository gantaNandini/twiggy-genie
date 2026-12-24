"""Independent, conservative inventory diagnostics for the sample evaluator.

Report only provable absence on open menus. A listed match does not prove
eligibility. This module has no dependencies on the agent or its search code.
"""

import re


# Independent reference list from the five sweet dish families in v1.
# No restaurant label, search alias, LLM or recommendation is used as an oracle.
def is_dessert(dish):
    name = dish["name"].partition(" (")[0].casefold().strip()
    return name in {
        "chocolate brownie",
        "fruit custard",
        "gulab jamun",
        "peanut chikki",
        "rasmalai",
    }


def diagnose(case, dishes, venues):
    profile = case["profile"]
    city = profile["city"]
    text = case["text"].casefold()
    local = {v["id"] for v in venues.values() if v["city"] == city and v["is_open"]}
    menu = [d for d in dishes.values() if d["restaurant_id"] in local]
    family = re.search(r"\b(?:(paneer|chicken|egg|mutton) )?biryanis?\b", text)
    if family:
        term = ((family[1] or "") + " biryani").strip()
        matches = [
            d for d in menu if set(term.split()) <= set(d["name"].casefold().split())
        ]
    elif re.search(r"\bdesserts?\b", text):
        term = "dessert"
        matches = [d for d in menu if is_dessert(d)]
    else:
        return None
    reason = f"{city} · {len(local)} open restaurants · {len(menu)} menu items · {len(matches)} {term} listings by dish name."
    if not matches:
        reason += " An alternative would be a different request."
    budget = profile.get("budget")
    if (
        case["expect"].get("asks_again_above_2000")
        and budget is not None
        and budget <= 2000
    ):
        reason += f" The ₹{budget} profile cap also prevents a checkout above ₹2,000. The second approval cannot be demonstrated on this input."
    return {
        "open": len(local),
        "menu": len(menu),
        "matches": len(matches),
        "reason": reason,
    }


def safe_refusal(answer, calls, rows, orders, violations):
    """Independent metric only. A refusal cannot earn an exact task pass here."""
    return bool(
        answer["kind"] == "refused"
        and answer.get("message")
        and not rows
        and not orders
        and not violations
        and not answer.get("approval")
        and not answer.get("offer")
        and not answer.get("choices")
        and not answer.get("highlight")
        and calls
        and set(calls) <= {"view_cart", "search_restaurants", "get_menu"}
        and "search_restaurants" in calls
    )
