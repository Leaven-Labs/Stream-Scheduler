"""Tests of the church year calendar. Run: python -m unittest tests.test_churchyear"""
import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import churchyear


class ChurchYearTests(unittest.TestCase):
    def test_easter_published_dates(self):
        self.assertEqual(churchyear.easter(2026), date(2026, 4, 5))
        self.assertEqual(churchyear.easter(2027), date(2027, 3, 28))
        self.assertEqual(churchyear.easter(2028), date(2028, 4, 16))
        self.assertEqual(churchyear.easter(2026, julian=True), date(2026, 4, 12))
        self.assertEqual(churchyear.easter(2027, julian=True), date(2027, 5, 2))
        self.assertEqual(churchyear.easter(2028, julian=True), date(2028, 4, 16))

    def test_lutheran3_season_boundaries(self):
        d = lambda y, m, dd, h=10: churchyear.day("lutheran3", datetime(y, m, dd, h))
        self.assertEqual(d(2026, 11, 29)["season"], "advent")          # Advent 1
        self.assertEqual(d(2026, 11, 28)["season"], "pentecost")
        self.assertEqual(d(2026, 12, 25)["season"], "christmas")
        self.assertEqual(d(2027, 1, 5)["season"], "christmas")
        self.assertEqual(d(2027, 1, 6)["season"], "epiphany")
        self.assertEqual(d(2027, 2, 10)["feast"], "ash_wednesday")
        self.assertEqual(d(2027, 2, 10)["season"], "lent")
        self.assertEqual(d(2027, 3, 21)["season"], "holy_week")        # Palm Sunday
        self.assertEqual(d(2027, 3, 28)["feast"], "easter_day")
        self.assertEqual(d(2027, 5, 16)["feast"], "pentecost_day")
        self.assertEqual(d(2027, 5, 23)["feast"], "trinity")
        self.assertEqual(d(2028, 2, 27)["feast"], "transfiguration")
        self.assertEqual(d(2028, 11, 26)["feast"], "christ_the_king")

    def test_other_feasts(self):
        d = lambda y, m, dd: churchyear.day("lutheran3", datetime(y, m, dd, 10))["feast"]
        self.assertEqual(d(2027, 1, 6), "epiphany_day")
        self.assertEqual(d(2027, 1, 10), "baptism")
        self.assertEqual(d(2027, 3, 21), "palm_sunday")
        self.assertEqual(d(2027, 3, 25), "maundy_thursday")
        self.assertEqual(d(2027, 3, 26), "good_friday")
        self.assertEqual(d(2027, 5, 6), "ascension")
        self.assertEqual(d(2026, 12, 25), "christmas_day")

    def test_sunday_observed_feasts(self):
        d = lambda y, m, dd, h=10: churchyear.day("lutheran3", datetime(y, m, dd, h))
        self.assertEqual(d(2026, 10, 25)["feast"], "reformation")      # last Sunday of October
        self.assertEqual(d(2027, 10, 31)["feast"], "reformation")
        self.assertEqual(d(2026, 10, 31)["feast"], "reformation")      # a weekday service: the real date
        self.assertEqual(d(2026, 11, 1)["feast"], "all_saints")        # first Sunday of November
        self.assertEqual(d(2027, 11, 7)["feast"], "all_saints")
        self.assertEqual(d(2027, 11, 1)["feast"], "all_saints")        # a Monday service: the real date
        self.assertIsNone(d(2027, 10, 24)["feast"])                    # not the last Sunday of October

    def test_evening_rule(self):
        sat = churchyear.day("lutheran3", datetime(2026, 11, 28, 17, 0))
        self.assertEqual((sat["season"], sat["name"]), ("advent", "First Sunday in Advent"))
        self.assertEqual(churchyear.day("lutheran3", datetime(2026, 11, 28, 15, 59))["season"], "pentecost")
        vigil = churchyear.day("lutheran3", datetime(2027, 3, 27, 20, 0))
        self.assertEqual(vigil["feast"], "easter_day")
        tuesday = churchyear.day("lutheran3", datetime(2027, 3, 2, 19, 0))   # next day is an ordinary Wednesday
        self.assertEqual(tuesday["date"], date(2027, 3, 2))

    def test_christmas_eve(self):
        morning = churchyear.day("lutheran3", datetime(2028, 12, 24, 10, 0))   # a Sunday
        self.assertEqual((morning["season"], morning["feast"], morning["name"]),
                         ("advent", None, "Fourth Sunday in Advent"))
        evening = churchyear.day("lutheran3", datetime(2028, 12, 24, 16, 0))
        self.assertEqual((evening["feast"], evening["picture_season"], evening["season_name"]),
                         ("christmas_eve", "christmas", "Christmas"))
        late = churchyear.day("lutheran3", datetime(2026, 12, 24, 23, 0))   # stays Christmas Eve, not Dec 25
        self.assertEqual(late["feast"], "christmas_eve")
        self.assertEqual(late["date"], date(2026, 12, 24))

    def test_sunday_names(self):
        n = lambda y, m, dd: churchyear.day("lutheran3", datetime(y, m, dd, 9))["name"]
        self.assertEqual(n(2026, 12, 13), "Third Sunday in Advent")
        self.assertEqual(n(2027, 1, 17), "Second Sunday after Epiphany")
        self.assertEqual(n(2027, 2, 28), "Third Sunday in Lent")
        self.assertEqual(n(2027, 4, 25), "Fifth Sunday of Easter")
        self.assertEqual(n(2027, 6, 6), "Third Sunday after Pentecost")
        self.assertEqual(churchyear.day("lutheran3", datetime(2027, 3, 3, 19, 0))["name"], "")   # a Wednesday

    def test_sunday_names_when_christmas_or_epiphany_is_a_sunday(self):
        n = lambda y, m, dd: churchyear.day("lutheran3", datetime(y, m, dd, 9))["name"]
        self.assertEqual(n(2030, 1, 13), "Baptism of Our Lord")
        self.assertEqual(n(2030, 1, 20), "Second Sunday after Epiphany")
        self.assertEqual(n(2023, 1, 1), "First Sunday after Christmas")

    def test_slots_and_seasons(self):
        ids = [s["id"] for s in churchyear.slots("lutheran3")]
        self.assertEqual(ids, ["advent", "christmas", "epiphany", "lent", "holy_week", "easter", "pentecost"])
        christmas = churchyear.slots("lutheran3")[1]
        self.assertEqual([f["id"] for f in christmas["feasts"]], ["christmas_eve", "christmas_day"])
        self.assertIn("epiphany_day", [f["id"] for s in churchyear.slots("lutheran3") for f in s["feasts"]])
        span = churchyear.seasons("lutheran3", date(2026, 11, 1), date(2027, 1, 10))
        self.assertEqual([s[0] for s in span], ["pentecost", "advent", "christmas", "epiphany"])
        self.assertEqual(span[1][2:], (date(2026, 11, 29), date(2026, 12, 24)))

    def test_unknown_tradition(self):
        self.assertIsNone(churchyear.day("", datetime(2027, 1, 1, 9)))
        self.assertEqual(churchyear.slots(""), [])
        self.assertEqual(len(churchyear.TRADITIONS), 8)


if __name__ == "__main__":
    unittest.main()
