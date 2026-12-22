"""Project catalogue coordinates onto the local OpenFreeMap city sheets."""

import json
import math
from functools import lru_cache

from store import CENTRES, ROOT, Schema, dish_index, restaurant_index

ATLAS = json.loads((ROOT / "static/maps/atlas.json").read_text(encoding="utf8"))


def pixel(city, lat, lng):
    a = ATLAS[city]
    y, x = a["origin"]

    def north(angle):
        return math.asinh(math.tan(math.radians(min(85, max(-85, angle)))))

    k = a["width"] * 2 ** a["zoom"] / a["span"]
    return (
        round(a["width"] / 2 + k * (lng - x) / 360),
        round(a["width"] / 2 + k * (north(y) - north(lat)) / (2 * math.pi)),
    )


@lru_cache(maxsize=150)
def source(rid):
    r = restaurant_index[rid]
    loc = pixel(r["city"], r["lat"], r["lng"])
    nearby = min(ATLAS[r["city"]]["labels"], key=lambda t: math.dist(loc, t[:2]))
    return loc, (
        "Near " + nearby[2] if math.dist(loc, nearby[:2]) <= 175 else r["city"]
    )


class Journey(Schema):
    name: str
    rating: float
    area: str
    city: str
    distance_km: float
    travel_minutes: int
    prep_minutes: int
    eta_minutes: int
    start: tuple[int, int]
    end: tuple[int, int]
    centre: bool


def journey(r, p, eta):
    origin, area = source(r.id)
    end = CENTRES[p.city] if p.lat is None else (p.lat, p.lng)
    return Journey(
        name=r.name,
        rating=r.rating,
        area=area,
        city=r.city,
        distance_km=r.distance_km,
        travel_minutes=r.travel_minutes,
        prep_minutes=eta - r.travel_minutes,
        eta_minutes=eta,
        start=origin,
        end=pixel(p.city, *end),
        centre=p.lat is None,
    )


def attach(answer, p):
    from commerce import location

    picks = answer.get("choices", []) or (
        [answer["highlight"]] if answer.get("highlight") else []
    )
    for d in picks:
        r = restaurant_index[dish_index[d["id"]]["restaurant_id"]]
        d["journey"] = journey(location(r, p), p, d["eta_minutes"]).model_dump()
    if picks:

        def say(d):
            j = d["journey"]
            return f"{d['name']} from {j['name']} in {j['city']}, rated {j['rating']} out of five. {j['distance_km']} kilometres away, about {j['eta_minutes']} minutes, {d['price'] * answer.get('quantity', 1)} rupees."

        if (
            len(picks) == 1
            and answer["kind"] == "suggestion"
            and answer.get("quantity", 1) == 1
        ):
            answer["speech"] = say(picks[0]) + " Would you like to review this dish?"
        elif answer["kind"] != "info" and not answer.get("highlight"):
            answer["speech"] = answer["message"] + " " + " ".join(say(d) for d in picks)
    if answer.get("highlight"):
        j = answer["highlight"]["journey"]
        answer["speech"] = (
            answer["message"]
            + f" {j['area']}, {j['city']}. Rated {j['rating']} out of five, {j['distance_km']} kilometres away."
        )
    if answer.get("cart") and (j := answer["cart"].get("journey")):
        answer["speech"] = (
            answer["message"]
            + f" The restaurant is rated {j['rating']} out of five and is {j['distance_km']} kilometres away."
        )
    return answer


def details(packet, cart, p, text):
    """A deterministic comparison for the current choices or cart."""
    import re

    from commerce import location

    picks = packet.get("picks", [])
    if picks:
        info = [
            journey(
                location(restaurant_index[dish_index[d["id"]]["restaurant_id"]], p),
                p,
                d["eta_minutes"],
            )
            for d in picks
        ]

        def desc(j):
            return f"{j.name} · {j.area}, {j.city} · ★ {j.rating} · {j.distance_km} km · {j.eta_minutes} min"

        focus = next(
            (
                i
                for i, k in enumerate(("first", "second", "third"))
                if k in text and i < len(info)
            ),
            None,
        )
        if focus is not None:
            message = desc(info[focus])
        elif re.search("closest|nearest|shortest distance", text):
            message = "Closest to you — " + desc(min(info, key=lambda j: j.distance_km))
        elif re.search("fastest|quickest|soonest", text):
            message = "Fastest estimate — " + desc(
                min(info, key=lambda j: j.eta_minutes)
            )
        elif re.search("best rated|highest rated|best rating|highest rating", text):
            message = "Highest restaurant rating — " + desc(
                max(info, key=lambda j: j.rating)
            )
        else:
            message = "\n".join(desc(j) for j in info)
        return {
            "kind": "info",
            "message": message,
            "choices": picks,
            "quantity": packet["args"]["quantity"],
        }
    if cart.get("journey"):
        j = cart["journey"]
        return {
            "kind": "info",
            "message": f"{j['name']} · {j['area']}, {j['city']} · ★ {j['rating']} · {j['distance_km']} km. About {j['eta_minutes']} minutes including {j['prep_minutes']} minutes of prep.",
            "journey": j,
            "suggestions": ["Review cart"],
        }
    return {
        "kind": "clarify",
        "message": "Which dish should I check for distance, ratings and delivery time?",
    }
