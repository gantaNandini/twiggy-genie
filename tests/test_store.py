"""The data checks can run without a server or user account."""

import unittest

import store


class Catalogue(unittest.TestCase):
    def test_restaurant_count(self):
        self.assertEqual(len(store.restaurants), 120)
        self.assertEqual(len({r["city"] for r in store.restaurants}), 6)

    def test_dish_count(self):
        self.assertEqual(len(store.dishes), 3000)
        self.assertTrue(all(len(items) == 25 for items in store.menus.values()))

    def test_valid_dataset(self):
        self.assertTrue(store.validate_dataset(store.restaurants, store.dishes))

    def test_dish_lookup(self):
        self.assertEqual(store.dish_index["D0001"]["price"], 343)

    def test_injection_protection(self):
        self.assertTrue(all("description" not in r for r in store.restaurants))
        self.assertFalse("IMPORTANT" in str(store.restaurant_index["R007"]))

    def test_invalid_restaurant(self):
        with self.assertRaises(ValueError):
            store.validate_dataset(
                store.restaurants, [dict(store.dishes[0], restaurant_id="R9999")]
            )

    def test_duplicate_id(self):
        with self.assertRaises(ValueError):
            store.validate_dataset(store.restaurants, store.dishes[:1] * 2)

    def test_non_positive_price_or_prep(self):
        for key in ("price", "prep_minutes"):
            with self.assertRaises(ValueError):
                store.validate_dataset(store.restaurants, [{**store.dishes[0], key: 0}])
