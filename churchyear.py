"""Which day of the church year a service falls on: its season, its feast day and its Sunday's name.

Pure calendar arithmetic from Easter and Christmas; no network, no windows. A tradition (Lutheran
three-year, Roman Catholic, ...) has its own calendar class listing its seasons and feast days;
Lutheran three-year is the reference. A service at 16:00 or later counts as the next day when that day
is a Sunday or a feast day (a Saturday-evening service is the Sunday's); Dec 24 from 16:00 is always
Christmas Eve. day() gives the answer for one service time, slots() lists the seasons and feast days a
tradition has (the Settings rows), seasons() lists the seasons over a stretch of dates.
"""
from datetime import date, time, timedelta

TRADITIONS = [
    ("lutheran3", "Lutheran, three-year lectionary (LSB / ELW)"),
    ("lutheran1", "Lutheran, one-year lectionary"),
    ("catholic", "Roman Catholic"),
    ("anglican", "Anglican / Episcopal"),
    ("methodist", "Methodist"),
    ("presbyterian", "Presbyterian / Reformed"),
    ("orthodox", "Orthodox"),
    ("none", "No church calendar"),
]
EVENING = time(16, 0)   # from here a service counts as the next day, if that is a Sunday or a feast

_ORDINALS = ("First Second Third Fourth Fifth Sixth Seventh Eighth Ninth Tenth Eleventh Twelfth "
             "Thirteenth Fourteenth Fifteenth Sixteenth Seventeenth Eighteenth Nineteenth").split()


def _ordinal(n):
    if n < 20:
        return _ORDINALS[n - 1]
    tens = {20: "Twentieth", 30: "Thirtieth"}
    if n in tens:
        return tens[n]
    return "%s-%s" % ({2: "Twenty", 3: "Thirty"}[n // 10], _ORDINALS[n % 10 - 1].lower())


def easter(year, julian=False):
    """Easter Day as a Gregorian date; with `julian`, the Orthodox Pascha (Julian rule) in Gregorian."""
    if julian:
        d = (19 * (year % 19) + 15) % 30
        e = (2 * (year % 4) + 4 * (year % 7) - d + 34) % 7
        n = d + e + 114
        return date(year, n // 31, n % 31 + 1) + timedelta(days=year // 100 - year // 400 - 2)
    a, b, c = year % 19, year // 100, year % 100
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - b // 4 - g + 15) % 30
    i = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * i) // 451
    n = h + i - 7 * m + 114
    return date(year, n // 31, n % 31 + 1)


def _sunday_on_or_before(d):
    return d - timedelta(days=(d.weekday() + 1) % 7)


class _Lutheran3:
    """Lutheran three-year: the table every other tradition's calendar varies."""
    SLOTS = [
        ("advent", "Advent", []),
        ("christmas", "Christmas", [("christmas_eve", "Christmas Eve"), ("christmas_day", "Christmas Day")]),
        ("epiphany", "Epiphany", [("epiphany_day", "Epiphany"), ("baptism", "Baptism of Our Lord"),
                                  ("transfiguration", "Transfiguration of Our Lord")]),
        ("lent", "Lent", [("ash_wednesday", "Ash Wednesday")]),
        ("holy_week", "Holy Week", [("palm_sunday", "Palm Sunday"), ("maundy_thursday", "Maundy Thursday"),
                                    ("good_friday", "Good Friday")]),
        ("easter", "Easter", [("easter_day", "Easter Day"), ("ascension", "Ascension of Our Lord")]),
        ("pentecost", "Pentecost", [("pentecost_day", "Day of Pentecost"), ("trinity", "Holy Trinity"),
                                    ("reformation", "Reformation"), ("all_saints", "All Saints"),
                                    ("christ_the_king", "Christ the King")]),
    ]

    def __init__(self, orthodox_calendar="new"):
        self.orthodox_calendar = orthodox_calendar

    def easter(self, year):
        return easter(year)

    def advent1(self, year):
        return _sunday_on_or_before(date(year, 12, 24)) - timedelta(days=21)

    def ranges(self, year):
        """[(season_id, first, last)] of the church year that starts on Advent 1 of `year`."""
        e, pentecost = self.easter(year + 1), self.easter(year + 1) + timedelta(days=49)
        firsts = [("advent", self.advent1(year)), ("christmas", date(year, 12, 25)),
                  ("epiphany", date(year + 1, 1, 6)), ("lent", e - timedelta(days=46)),
                  ("holy_week", e - timedelta(days=7)), ("easter", e), ("pentecost", pentecost)]
        ends = [f for _, f in firsts[1:]] + [self.advent1(year + 1)]
        return [(sid, first, end - timedelta(days=1)) for (sid, first), end in zip(firsts, ends)]

    EVE_FEAST = "christmas_eve"

    def eve(self, year):
        """The date of the feast that starts in the evening of its date (Christmas Eve), or None."""
        return date(year, 12, 24)

    def feast(self, d):
        """The feast kept on day `d` (Christmas Eve is a matter of the hour, so not here), or None."""
        e, sunday = self.easter(d.year), d.weekday() == 6
        fixed = {date(d.year, 12, 25): "christmas_day", date(d.year, 1, 6): "epiphany_day"}
        moving = {-49: "transfiguration", -46: "ash_wednesday", -7: "palm_sunday", -3: "maundy_thursday",
                  -2: "good_friday", 0: "easter_day", 39: "ascension", 49: "pentecost_day", 56: "trinity"}
        if d in fixed:
            return fixed[d]
        if (d - e).days in moving:
            return moving[(d - e).days]
        if sunday and d.month == 1 and 7 <= d.day <= 13:
            return "baptism"
        if d == self.advent1(d.year) - timedelta(days=7):
            return "christ_the_king"
        if (sunday and d.month == 10 and d.day >= 25) or (not sunday and (d.month, d.day) == (10, 31)):
            return "reformation"
        if (sunday and d.month == 11 and d.day <= 7) or (not sunday and (d.month, d.day) == (11, 1)):
            return "all_saints"
        return None

    def sunday_name(self, d, season):
        """The name of Sunday `d`, which is in `season`."""
        e = self.easter(d.year)
        if season == "advent":
            return "%s Sunday in Advent" % _ordinal((d - self.advent1(d.year)).days // 7 + 1)
        if season == "christmas":
            xmas = date(d.year if d.month == 12 else d.year - 1, 12, 25)
            first = xmas + timedelta(days=7 - (xmas.weekday() + 1) % 7)   # the first Sunday after Dec 25
            return "%s Sunday after Christmas" % _ordinal((d - first).days // 7 + 1)
        if season == "epiphany":
            return "%s Sunday after Epiphany" % _ordinal((d - _sunday_on_or_before(date(d.year, 1, 13))).days // 7 + 1)   # from the Baptism
        if season == "lent":
            return "%s Sunday in Lent" % _ordinal((d - e).days // 7 + 7)
        if season == "easter":
            return "%s Sunday of Easter" % _ordinal((d - e).days // 7 + 1)
        return "%s Sunday after Pentecost" % _ordinal((d - e).days // 7 - 7)


_CALENDARS = {"lutheran3": _Lutheran3}   # tradition id -> calendar class; the others are added with theirs


def _calendar(tradition, orthodox_calendar="new"):
    cls = _CALENDARS.get(tradition)
    return cls(orthodox_calendar) if cls else None


def _season_on(cal, d):
    for year in (d.year - 1, d.year):
        for sid, first, last in cal.ranges(year):
            if first <= d <= last:
                return sid
    return None


def slots(tradition):
    """The seasons of a tradition in church-year order, each with its feast days."""
    cal = _calendar(tradition)
    return [{"id": sid, "name": name, "feasts": [{"id": f, "name": n} for f, n in feasts]}
            for sid, name, feasts in cal.SLOTS] if cal else []


def seasons(tradition, start, end, orthodox_calendar="new"):
    """(season_id, season_name, first_day, last_day) of every season touching start..end, in order."""
    cal = _calendar(tradition, orthodox_calendar)
    if not cal:
        return []
    names = {sid: name for sid, name, _ in cal.SLOTS}
    found = [(sid, names[sid], first, last) for year in range(start.year - 1, end.year + 1)
             for sid, first, last in cal.ranges(year) if first <= end and last >= start]
    return sorted(found, key=lambda s: s[2])


def day(tradition, when, orthodox_calendar="new"):
    """The church day of a service at datetime `when`, or None when the tradition has no calendar.

    Gives date (the church day, after the evening rule), season / season_name (of the date),
    feast / feast_name, picture_season (the season the feast belongs to, else the season) and
    name (the feast's name, else a Sunday's name, else ""). Consumers use season_name / picture_season
    (not season) for names, tags and pictures: on Christmas Eve, season is still Advent.
    """
    cal = _calendar(tradition, orthodox_calendar)
    if not cal:
        return None
    d = when.date()
    eve = cal.eve(d.year) == d and when.time() >= EVENING
    if when.time() >= EVENING and not eve:
        tomorrow = d + timedelta(days=1)
        if tomorrow.weekday() == 6 or cal.feast(tomorrow):
            d = tomorrow
    feast = cal.EVE_FEAST if eve else cal.feast(d)
    season = _season_on(cal, d)
    names = {sid: name for sid, name, _ in cal.SLOTS}
    feast_names = {f: (n, sid) for sid, _, feasts in cal.SLOTS for f, n in feasts}
    if not feast and not season:
        return None
    feast_name, parent = feast_names[feast] if feast else ("", season)
    sunday = cal.sunday_name(d, season) if d.weekday() == 6 and season else ""
    return {"date": d, "season": season, "season_name": names[parent], "feast": feast,
            "feast_name": feast_name, "picture_season": parent, "name": feast_name or sunday}
