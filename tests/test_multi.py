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
