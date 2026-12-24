"""Two-item requests and filters carried between searches."""

import pytest

import multi
from genie import parse


@pytest.mark.parametrize(
    "text",
    ["paneer and a dessert", "dal makhani aur jeera rice", "idli plus vada"],
)
def test_two_foods_are_seen(text):
    assert len(multi.foods(text, parse)) == 2


@pytest.mark.parametrize(
    "text",
    [
        "something spicy under 300",
        "paneer with no peanuts and no dairy",
        "dosa or idli",
        "swap paneer and add rice",
        "chicken biryani for two",
    ],
)
def test_other_requests_are_left_alone(text):
    assert multi.foods(text, parse) == []


def test_earlier_spice_is_not_carried_into_a_dessert_search():
    import meal

    empty = dict(query="", cuisine=None, restaurant=None, diet="veg", exclude_allergens=[],
                 min_spice=0, max_spice=5, max_total=None, max_eta=None, min_rating=0, quantity=1)
    prior = {"plan": dict(empty, min_spice=4), "snack": False}
    plan, _ = meal.merge(dict(empty, query="dessert"), prior, "now a dessert", False, None)
    assert (plan["min_spice"], plan["max_spice"]) == (0, 5)
    plan, _ = meal.merge(dict(empty, query="paneer"), prior, "now paneer", False, None)
    assert plan["min_spice"] == 4
