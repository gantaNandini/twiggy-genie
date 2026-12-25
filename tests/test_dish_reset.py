import pytest

import meal

EMPTY = dict(query="", cuisine=None, restaurant=None, diet="nonveg", exclude_allergens=[],
             min_spice=0, max_spice=5, max_total=None, max_eta=None, min_rating=0, quantity=1)
PRIOR = {"plan": dict(EMPTY, query="biryani"), "snack": False}


@pytest.mark.parametrize(
    "text, query",
    [("not briyani", "biryani"), ("no biryani please", "biryani"), ("something spicy", ""), ("a full meal", "")],
)
def test_earlier_dish_is_dropped(text, query):
    plan, _ = meal.merge(dict(EMPTY, query=query), PRIOR, text, False, None)
    assert plan["query"] == ""


@pytest.mark.parametrize("text", ["something cheaper", "under 300", "no peanuts"])
def test_earlier_dish_is_kept_for_refinements(text):
    plan, _ = meal.merge(dict(EMPTY), PRIOR, text, False, None)
    assert plan["query"] == "biryani"


@pytest.mark.parametrize("text", ["not biryani", "a full meal"])
def test_model_cannot_bring_the_dish_back(text):
    assert meal.forget_dish(dict(EMPTY, query="biryani"), PRIOR, text)["query"] == ""


def test_model_keeps_a_dish_the_user_names():
    plan = meal.forget_dish(dict(EMPTY, query="biryani"), PRIOR, "a biryani meal")
    assert plan["query"] == "biryani"
