"""Name-based menu categories. Neither venue marketing nor dish names confer eligibility."""

import re
from typing import Literal

from language import SPELLINGS, normalize_food
from store import dish_index

Category = Literal["dessert", "snack", "biryani"]
DESSERTS = frozenset(
    {"chocolate brownie", "fruit custard", "gulab jamun", "peanut chikki", "rasmalai"}
)
SNACKS = frozenset(
    {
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
)
CATEGORY_WORDS = {
    "dessert": "dessert",
    "desserts": "dessert",
    "sweet": "dessert",
    "sweets": "dessert",
    "meetha": "dessert",
    "mithai": "dessert",
    "snack": "snack",
}


def base_name(d):
    return d["name"].split(" (")[0].strip().casefold()


def belongs(d, category):
    name = base_name(d)
    if category == "dessert":
        return name in DESSERTS
    if category == "snack":
        return name in SNACKS
    if category == "biryani":
        return "biryani" in name.split()
    return category is None


FOOD_WORDS = frozenset(w for d in dish_index.values() for w in base_name(d).split())


def tokenize(text):
    return re.findall(r"[^\W_]+", text.casefold())


def terms_for(query, city):
    terms = tokenize(normalize_food(query))
    if "biryani" in terms and city == "Hyderabad":
        terms = [w for w in terms if w not in {"hyderabad", "in", "hyd"}]
    return set(terms)


def matches(d, terms, venue_words=()):
    """Known food words must match the dish itself, even at 'Biryani Express'."""
    words = set(tokenize(d["name"]))
    for term in terms:
        if term in CATEGORY_WORDS:
            if not belongs(d, CATEGORY_WORDS[term]):
                return False
        elif term in FOOD_WORDS:
            if term not in words:
                return False
        elif term not in words and term not in venue_words:
            return False
    return True


def vocabulary():
    # Menu browser gets the same aliases and categories, with no account data.
    return dict(
        aliases=SPELLINGS,
        foods=sorted(FOOD_WORDS),
        categories=CATEGORY_WORDS,
        dessert=sorted(DESSERTS),
        snack=sorted(SNACKS),
    )
