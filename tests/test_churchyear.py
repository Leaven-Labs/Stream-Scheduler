"""Tests of the church year calendar. Run: python -m unittest tests.test_churchyear"""
import os
import sys
import unittest
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import churchyear
import titles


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

    def test_evening_rule_only_moves_to_a_sunday_from_a_non_feast_day(self):
        for tradition in ("lutheran3", "catholic", "none"):
            maundy = churchyear.day(tradition, datetime(2027, 3, 25, 19, 0))
            self.assertEqual(maundy["feast"], "maundy_thursday" if tradition != "none" else None, tradition)
            self.assertEqual(maundy["date"], date(2027, 3, 25) if tradition != "none" else maundy["date"])
        self.assertEqual(churchyear.day("lutheran3", datetime(2027, 10, 31, 19, 0))["feast"], "reformation")
        self.assertNotEqual(churchyear.day("lutheran3", datetime(2027, 2, 9, 19, 0))["feast"], "ash_wednesday")
        self.assertEqual(churchyear.day("lutheran3", datetime(2027, 2, 9, 19, 0))["date"], date(2027, 2, 9))
        self.assertEqual(churchyear.day("lutheran3", datetime(2026, 11, 28, 17, 0))["name"], "First Sunday in Advent")
        self.assertEqual(churchyear.day("lutheran3", datetime(2027, 3, 27, 20, 0))["feast"], "easter_day")

    def test_catholic_holy_family(self):
        self.assertEqual(churchyear.day("catholic", datetime(2026, 12, 27, 9))["name"], "The Holy Family")
        self.assertEqual(churchyear.day("catholic", datetime(2022, 12, 30, 9))["name"], "The Holy Family")
        self.assertEqual(churchyear.day("catholic", datetime(2022, 12, 31, 9))["name"], "")
        self.assertEqual(churchyear.day("catholic", datetime(2027, 1, 3, 9))["name"], "Epiphany")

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

    def test_published_dates_other_years(self):
        d = lambda y, m, dd: churchyear.day("lutheran3", datetime(y, m, dd, 10))["feast"]
        for y, ash, asc, tr in ((2026, (2, 18), (5, 14), (2, 15)), (2028, (3, 1), (5, 25), (2, 27))):
            self.assertEqual(d(y, *ash), "ash_wednesday")
            self.assertEqual(d(y, *asc), "ascension")
            self.assertEqual(d(y, *tr), "transfiguration")
        self.assertEqual(churchyear.easter(2035), date(2035, 3, 25))     # early Easter
        self.assertEqual(d(2035, 3, 25), "easter_day")
        self.assertEqual(d(2035, 2, 7), "ash_wednesday")
        self.assertEqual(d(2035, 5, 3), "ascension")
        self.assertEqual(churchyear.easter(2038), date(2038, 4, 25))     # late Easter
        self.assertEqual(d(2038, 4, 25), "easter_day")
        self.assertEqual(d(2038, 3, 10), "ash_wednesday")
        self.assertEqual(d(2038, 6, 3), "ascension")

    def test_one_year_pre_lent(self):
        d = churchyear.day("lutheran1", datetime(2027, 1, 24, 9))
        self.assertEqual((d["season"], d["feast"]), ("pre_lent", "septuagesima"))
        self.assertEqual(churchyear.day("lutheran1", datetime(2028, 2, 13, 9))["feast"], "septuagesima")
        self.assertNotIn("pre_lent", [s["id"] for s in churchyear.slots("lutheran3")])
        self.assertEqual(churchyear.day("lutheran1", datetime(2027, 1, 23, 9))["season"], "epiphany")
        self.assertEqual(churchyear.day("lutheran1", datetime(2027, 2, 9, 9))["season"], "pre_lent")
        self.assertEqual(churchyear.day("lutheran1", datetime(2027, 2, 10, 9))["feast"], "ash_wednesday")
        self.assertEqual(churchyear.day("lutheran1", datetime(2027, 1, 17, 9))["feast"], "transfiguration")

    def test_catholic(self):
        d = lambda y, m, dd: churchyear.day("catholic", datetime(y, m, dd, 9))
        self.assertEqual(d(2027, 1, 3)["feast"], "epiphany_day")       # US: the Sunday Jan 2-8
        self.assertEqual(d(2027, 1, 9)["season"], "christmas")         # Christmas runs to the Baptism
        self.assertEqual(d(2027, 1, 10)["feast"], "baptism")
        self.assertEqual(d(2027, 1, 11)["season"], "ordinary")
        self.assertEqual(d(2027, 1, 17)["name"], "Second Sunday in Ordinary Time")
        self.assertEqual(d(2026, 8, 6)["feast"], "transfiguration")
        self.assertEqual(d(2027, 6, 6)["season"], "ordinary")
        self.assertEqual(d(2027, 6, 6)["name"], "Tenth Sunday in Ordinary Time")
        self.assertEqual(d(2027, 11, 21)["name"], "Christ the King")
        self.assertEqual(d(2027, 11, 14)["name"], "Thirty-third Sunday in Ordinary Time")
        self.assertNotIn("reformation", [f["id"] for s in churchyear.slots("catholic") for f in s["feasts"]])
        self.assertEqual(d(2026, 12, 13)["name"], "Third Sunday of Advent")
        self.assertEqual(d(2027, 2, 14)["name"], "First Sunday of Lent")
        self.assertEqual(d(2027, 5, 16)["feast"], "pentecost_day")
        self.assertEqual(d(2027, 5, 17)["season"], "ordinary")

    def test_catholic_baptism_on_monday(self):
        d = lambda y, m, dd: churchyear.day("catholic", datetime(y, m, dd, 9))
        self.assertEqual(d(2029, 1, 7)["feast"], "epiphany_day")       # Epiphany Jan 7
        self.assertEqual(d(2029, 1, 8)["feast"], "baptism")
        self.assertEqual(d(2029, 1, 14)["name"], "Second Sunday in Ordinary Time")

    def test_rcl_family_names(self):
        for t in ("anglican", "methodist", "presbyterian"):
            self.assertEqual(churchyear.day(t, datetime(2027, 3, 28, 9))["feast"], "easter_day")
            self.assertEqual(churchyear.day(t, datetime(2026, 11, 22, 9))["feast"], "christ_the_king")
            self.assertIsNone(churchyear.day(t, datetime(2026, 10, 31, 9))["feast"])
        self.assertNotIn("reformation", [f["id"] for s in churchyear.slots("anglican") for f in s["feasts"]])

    def test_orthodox(self):
        new = lambda y, m, dd, h=9: churchyear.day("orthodox", datetime(y, m, dd, h), "new")
        old = lambda y, m, dd, h=9: churchyear.day("orthodox", datetime(y, m, dd, h), "old")
        self.assertEqual(new(2027, 5, 2)["feast"], "easter_day")       # Pascha
        self.assertEqual(new(2027, 5, 2)["season"], "pascha")
        self.assertEqual(new(2027, 3, 15)["season"], "great_lent")     # Clean Monday = Pascha - 48
        self.assertEqual(new(2027, 3, 14)["season"], "theophany")
        self.assertEqual(new(2027, 4, 17)["season"], "great_lent")     # Lazarus Saturday
        self.assertEqual(new(2027, 4, 25)["feast"], "palm_sunday")
        self.assertEqual(new(2026, 12, 25)["feast"], "christmas_day")
        self.assertEqual(old(2027, 1, 7)["feast"], "christmas_day")
        self.assertEqual(old(2026, 12, 25)["season"], "nativity_fast")
        self.assertEqual(new(2026, 12, 25)["season_name"], "Nativity")
        self.assertEqual(new(2026, 12, 24, 17)["feast"], "christmas_eve")
        self.assertEqual(old(2027, 1, 6, 17)["feast"], "christmas_eve")
        self.assertEqual(old(2027, 1, 6, 17)["picture_season"], "christmas")
        self.assertEqual(old(2026, 12, 24, 17)["season"], "nativity_fast")
        self.assertEqual(old(2027, 1, 19)["feast"], "epiphany_day")
        self.assertEqual(new(2027, 1, 6)["feast"], "epiphany_day")
        self.assertEqual(new(2027, 5, 9)["name"], "Second Sunday of Pascha")
        self.assertEqual(new(2027, 6, 27)["name"], "First Sunday after Pentecost")

    def test_no_church_calendar(self):
        d = lambda y, m, dd, h=10: churchyear.day("none", datetime(y, m, dd, h))
        self.assertEqual(d(2026, 12, 1)["season"], "christmas")
        self.assertEqual(d(2027, 1, 6)["season"], "christmas")
        self.assertIsNone(d(2027, 1, 7))
        self.assertEqual(d(2027, 3, 21)["season"], "easter")           # Palm Sunday
        self.assertEqual(d(2027, 4, 4)["season"], "easter")            # the Sunday after Easter
        self.assertIsNone(d(2027, 4, 5))
        self.assertEqual(d(2027, 3, 26)["feast"], "good_friday")
        self.assertEqual(d(2026, 12, 24, 17)["feast"], "christmas_eve")
        self.assertEqual([s["id"] for s in churchyear.slots("none")], ["christmas", "easter"])

    def test_every_tradition_covers_three_years(self):
        for t, _ in churchyear.TRADITIONS:
            if t == "none":
                continue
            for calendar in ("new", "old"):
                for offset in range(3 * 366):
                    when = datetime(2026, 1, 1, 10) + timedelta(days=offset)
                    self.assertIsNotNone(churchyear.day(t, when, calendar), f"{t} {calendar} {when:%Y-%m-%d}")

    def test_catholic_published_dates(self):
        d = lambda y, m, dd: churchyear.day("catholic", datetime(y, m, dd, 9))
        self.assertEqual(d(2026, 6, 14)["name"], "Eleventh Sunday in Ordinary Time")
        self.assertEqual(d(2028, 6, 25)["name"], "Twelfth Sunday in Ordinary Time")
        self.assertEqual(d(2026, 11, 22)["feast"], "christ_the_king")
        self.assertEqual(d(2028, 11, 26)["feast"], "christ_the_king")
        self.assertEqual(d(2026, 2, 18)["feast"], "ash_wednesday")
        self.assertEqual(d(2028, 3, 1)["feast"], "ash_wednesday")
        self.assertEqual(d(2028, 1, 2)["feast"], "epiphany_day")
        self.assertEqual(d(2028, 1, 9)["feast"], "baptism")
        self.assertEqual(d(2035, 3, 25)["feast"], "easter_day")         # early Easter
        self.assertEqual(d(2035, 2, 7)["feast"], "ash_wednesday")
        self.assertEqual(d(2038, 4, 25)["feast"], "easter_day")         # late Easter
        self.assertEqual(d(2038, 3, 10)["feast"], "ash_wednesday")

    def test_catholic_ascension_on_sunday(self):
        d = lambda y, m, dd: churchyear.day("catholic", datetime(y, m, dd, 9))
        self.assertEqual(d(2027, 5, 9)["feast"], "ascension")
        self.assertIsNone(d(2027, 5, 6)["feast"])

    def test_orthodox_published_dates(self):
        d = lambda y, m, dd, cal="new": churchyear.day("orthodox", datetime(y, m, dd, 9), cal)
        for y, m, dd in ((2026, 4, 12), (2028, 4, 16), (2035, 4, 29), (2038, 4, 25)):
            self.assertEqual(d(y, m, dd)["feast"], "easter_day")
        self.assertEqual(d(2026, 2, 23)["season"], "great_lent")        # Clean Monday
        self.assertEqual(d(2026, 2, 22)["season"], "theophany")
        self.assertEqual(d(2028, 2, 28)["season"], "great_lent")
        self.assertEqual(d(2028, 2, 27)["season"], "theophany")
        self.assertEqual(d(2028, 1, 7, "old")["feast"], "christmas_day")
        self.assertEqual(d(2028, 1, 19, "old")["feast"], "epiphany_day")

    def test_one_year_early_and_late_easter(self):
        d = lambda y, m, dd: churchyear.day("lutheran1", datetime(y, m, dd, 9))
        self.assertEqual(d(2035, 1, 21)["feast"], "septuagesima")       # Easter Mar 25 - 63
        self.assertEqual(d(2035, 2, 6)["season"], "pre_lent")           # the day before Ash Wednesday
        self.assertEqual(d(2038, 2, 21)["feast"], "septuagesima")       # Easter Apr 25 - 63
        self.assertEqual(d(2038, 3, 9)["season"], "pre_lent")
        self.assertEqual(d(2038, 3, 10)["feast"], "ash_wednesday")

    def test_unknown_tradition(self):
        self.assertIsNone(churchyear.day("", datetime(2027, 1, 1, 9)))
        self.assertEqual(churchyear.slots(""), [])
        self.assertEqual(len(churchyear.TRADITIONS), 8)


if __name__ == "__main__":
    unittest.main()


class TitlesChurchTest(unittest.TestCase):
    def test_fills_when_given_and_keeps_braces_otherwise(self):
        when = datetime(2026, 12, 13, 9)
        self.assertEqual(titles.render("{feast} - {date}", when, more={"season": "Advent", "feast": "Third Sunday in Advent"}),
                         "Third Sunday in Advent - December 13, 2026")
        self.assertEqual(titles.render("{season}", when), "{season}")
