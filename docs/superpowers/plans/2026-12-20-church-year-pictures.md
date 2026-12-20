# Church Year Pictures Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Streams get the picture of their church season or feast day, the YouTube channel banner follows the season, and titles can say `{season}` and `{feast}`, all from the user's own pictures and chosen tradition.

**Architecture:** A pure-Python calendar module (`churchyear.py`) answers "what day in the church year is this service" for each tradition. A picture store (`pictures.py`) keeps the user's chosen files in the app's folder. `engine.py` decides each stream's picture with one function, re-sends thumbnails that changed, and keeps the channel banner in step; the windows (`churchui.py`, `dialogs.py`, `mainwindow.py`) show and edit it.

**Tech Stack:** Python 3, PySide6-Essentials (Qt widgets, `QImageReader`), standard library only otherwise; tests with `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-20-church-year-pictures-design.md` (read it with this plan; every task implements a numbered section of it).

## Global Constraints

- No new dependency. `requirements.txt` stays as is. Install it to run tests: `pip install -r requirements.txt`.
- Offline: no network call to learn any date.
- Existing schedules must not change: `follow_church_year` missing = off; per-stream `church_year` missing = as the schedule.
- Streams created before this feature (entry without `"picture"`) count as already right: nothing is re-sent.
- Banner: JPG/PNG, ≤ 6 MB, ≥ 2048×1152, 16:9. Thumbnail: JPG/PNG, ≤ 2 MB (existing `youtube.thumbnail_problem`), 1280×720 recommended.
- Evening rule: a service at **16:00 or later** counts as the next day when the next day is a Sunday and the service's own day is not a feast day. Dec 24 from 16:00 is always Christmas Eve.
- Christmas Eve's parent season is Christmas (picture fallback, `{season}`, tag).
- The channel banner follows seasons only; a season without a banner uses the everyday banner, else leaves it.
- Backups stay one JSON file; old backups restore unchanged.
- Labels and messages in the app's existing plain-English voice (full sentences, no jargon).
- Run all tests with `python -m unittest discover tests -v` and the window smoke test with `QT_QPA_PLATFORM=offscreen python app.py --uitest`; both must pass at the end of every task that touches windows.

## Review Focus

1. **Changing the denomination** with pictures already set: slots whose id exists in both traditions keep their picture; the rest are dropped only after a confirmation naming them. Test in Task 8.
2. **A picture file deleted from the app's pictures folder** (or a backup missing one): the stream falls back down the chain as if the slot were empty, Upcoming says the picture is missing; nothing crashes. Test in Task 5.
3. **YouTube refusing the banner** (channel not verified, image too small, quota): History shows YouTube's reason, alert sent once, retried after `engine.RETRY_AFTER`, scheduling of streams unaffected. Test in Task 6.
4. **A per-stream time change across the 16:00 line** (Saturday 10:00 moved to 17:00): the stream's season, feast, picture and `{feast}` follow the new time. Test in Task 5.
5. **Restoring a backup on a computer without a tradition set, or setting the tradition to none** while the banner switch was on: the original banner is put back once, and no thumbnail is re-sent for streams that were created before. Test in Task 6.

---

### Task 1: The church year calendar (Lutheran three-year, evening rule, Sunday names)

Spec §1, §8 (names).

**Files:**
- Create: `churchyear.py`
- Test: `tests/test_churchyear.py`

**Interfaces:**
- Produces:
  - `TRADITIONS: list[tuple[str, str]]` — `(id, label)` in the spec's order: `lutheran3` "Lutheran, three-year lectionary (LSB / ELW)", `lutheran1` "Lutheran, one-year lectionary", `catholic` "Roman Catholic", `anglican` "Anglican / Episcopal", `methodist` "Methodist", `presbyterian` "Presbyterian / Reformed", `orthodox` "Orthodox", `none` "No church calendar". (Only `lutheran3` is filled in this task; Task 2 adds the rest.)
  - `EVENING = time(16, 0)`
  - `easter(year: int, julian: bool = False) -> date` (Gregorian date; with `julian`, the Orthodox Pascha converted to Gregorian)
  - `day(tradition: str, when: datetime, orthodox_calendar: str = "new") -> dict | None` → `{"date": date (the church day, after the evening rule), "season": str, "season_name": str, "feast": str | None, "feast_name": str, "picture_season": str, "name": str}`. `picture_season` is the feast's parent season (Christmas Eve → `christmas`) else `season`. `name` is the feast name, else on a Sunday the Sunday's name, else `""`. `None` for an unknown/empty tradition, and for `none` outside its seasons and feasts.
  - `slots(tradition: str) -> list[dict]` → `[{"id": season_id, "name": str, "feasts": [{"id": feast_id, "name": str}]}]` in church-year order starting with Advent (the Settings rows).
  - `seasons(tradition: str, start: date, end: date, orthodox_calendar: str = "new") -> list[tuple[str, str, date, date]]` → `(season_id, season_name, first_day, last_day)` for every season touching `[start, end]`.
  - Stable ids: seasons `advent christmas epiphany lent holy_week easter pentecost`; feasts `christmas_eve christmas_day epiphany baptism transfiguration ash_wednesday palm_sunday maundy_thursday good_friday easter_day ascension pentecost_day trinity reformation all_saints christ_the_king`.

- [ ] **Step 1: Write the failing tests** in `tests/test_churchyear.py` (`unittest.TestCase`, `sys.path` insert as in `tests/test_core.py`):

```python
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

def test_sunday_names(self):
    n = lambda y, m, dd: churchyear.day("lutheran3", datetime(y, m, dd, 9))["name"]
    self.assertEqual(n(2026, 12, 13), "Third Sunday in Advent")
    self.assertEqual(n(2027, 1, 17), "Second Sunday after Epiphany")
    self.assertEqual(n(2027, 2, 28), "Third Sunday in Lent")
    self.assertEqual(n(2027, 4, 25), "Fifth Sunday of Easter")
    self.assertEqual(n(2027, 6, 6), "Third Sunday after Pentecost")
    self.assertEqual(churchyear.day("lutheran3", datetime(2027, 3, 3, 19, 0))["name"], "")   # a Wednesday

def test_slots_and_seasons(self):
    ids = [s["id"] for s in churchyear.slots("lutheran3")]
    self.assertEqual(ids, ["advent", "christmas", "epiphany", "lent", "holy_week", "easter", "pentecost"])
    christmas = churchyear.slots("lutheran3")[1]
    self.assertEqual([f["id"] for f in christmas["feasts"]], ["christmas_eve", "christmas_day"])
    span = churchyear.seasons("lutheran3", date(2026, 11, 1), date(2027, 1, 10))
    self.assertEqual([s[0] for s in span], ["pentecost", "advent", "christmas", "epiphany"])
    self.assertEqual(span[1][2:], (date(2026, 11, 29), date(2026, 12, 24)))

def test_unknown_tradition(self):
    self.assertIsNone(churchyear.day("", datetime(2027, 1, 1, 9)))
```

- [ ] **Step 2: Run** `python -m unittest tests.test_churchyear -v` — expect `ModuleNotFoundError: No module named 'churchyear'`.

- [ ] **Step 3: Implement `churchyear.py`.** Approach: per tradition, a function `_year(tradition, church_year_start: date) -> list of (first, last, season_id)` and a function `_feasts(tradition, year) -> dict[date, feast_id]` built from Easter and Christmas; `day()` first applies the evening rule (if `when.time() >= EVENING` and the next date is a Sunday or a feast, or the date is Dec 24 → treat as Christmas Eve), then looks the church day up. Sunday names: count Sundays from the season's first Sunday (Advent, Lent) or from the feast that opens it (after Epiphany: Sundays after Jan 6 excluding Baptism and Transfiguration count by position; Easter: Easter Day is the first Sunday of Easter; after Pentecost: Trinity is not numbered, the Sunday after it is "Second Sunday after Pentecost"), with ordinal words `First … Twenty-Eighth`. A Sunday that is a feast takes the feast's name. Module docstring in the style of the other modules.

- [ ] **Step 4: Run** `python -m unittest tests.test_churchyear -v` — all pass.

- [ ] **Step 5: Commit** `git add churchyear.py tests/test_churchyear.py && git commit -m "Church year calendar: seasons, feasts and Sunday names (Lutheran three-year)"`

---

### Task 2: The other traditions

Spec §1 (table, Orthodox sub-choice, No church calendar, Catholic Epiphany rule).

**Files:**
- Modify: `churchyear.py`
- Test: `tests/test_churchyear.py`

**Interfaces:**
- Consumes: Task 1's functions; adds data for every id in `TRADITIONS`.
- Produces: extra season ids `pre_lent` (one-year), `ordinary` (Catholic, two spans), `nativity_fast`, `theophany`, `great_lent`, `pascha` (Orthodox, reusing `holy_week`, `pentecost`, `christmas` where the name differs only by wording: Orthodox `christmas` is named "Nativity"); extra feast ids `septuagesima sexagesima quinquagesima` (one-year).

- [ ] **Step 1: Write the failing tests:**

```python
def test_one_year_pre_lent(self):
    d = churchyear.day("lutheran1", datetime(2027, 1, 24, 9))
    self.assertEqual((d["season"], d["feast"]), ("pre_lent", "septuagesima"))
    self.assertEqual(churchyear.day("lutheran1", datetime(2028, 2, 13, 9))["feast"], "septuagesima")
    self.assertNotIn("pre_lent", [s["id"] for s in churchyear.slots("lutheran3")])

def test_catholic(self):
    d = lambda y, m, dd: churchyear.day("catholic", datetime(y, m, dd, 9))
    self.assertEqual(d(2027, 1, 3)["feast"], "epiphany")           # US: the Sunday Jan 2-8
    self.assertEqual(d(2027, 1, 9)["season"], "christmas")         # Christmas runs to the Baptism
    self.assertEqual(d(2027, 1, 10)["feast"], "baptism")
    self.assertEqual(d(2027, 1, 11)["season"], "ordinary")
    self.assertEqual(d(2027, 1, 17)["name"], "Second Sunday in Ordinary Time")
    self.assertEqual(d(2026, 8, 6)["feast"], "transfiguration")
    self.assertEqual(d(2027, 6, 6)["season"], "ordinary")
    self.assertNotIn("reformation", [f["id"] for s in churchyear.slots("catholic") for f in s["feasts"]])
    self.assertEqual(d(2026, 12, 13)["name"], "Third Sunday of Advent")

def test_rcl_family_names(self):
    for t in ("anglican", "methodist", "presbyterian"):
        self.assertEqual(churchyear.day(t, datetime(2027, 3, 28, 9))["feast"], "easter_day")
        self.assertEqual(churchyear.day(t, datetime(2026, 11, 22, 9))["feast"], "christ_the_king")
    self.assertNotIn("reformation", [f["id"] for s in churchyear.slots("anglican") for f in s["feasts"]])

def test_orthodox(self):
    new = lambda y, m, dd: churchyear.day("orthodox", datetime(y, m, dd, 9), "new")
    old = lambda y, m, dd: churchyear.day("orthodox", datetime(y, m, dd, 9), "old")
    self.assertEqual(new(2027, 5, 2)["feast"], "easter_day")       # Pascha
    self.assertEqual(new(2027, 3, 15)["season"], "great_lent")     # Clean Monday = Pascha - 48
    self.assertEqual(new(2026, 12, 25)["feast"], "christmas_day")
    self.assertEqual(old(2027, 1, 7)["feast"], "christmas_day")
    self.assertEqual(old(2026, 12, 25)["season"], "nativity_fast")
    self.assertEqual(new(2026, 12, 25)["season_name"], "Nativity")

def test_no_church_calendar(self):
    d = lambda y, m, dd, h=10: churchyear.day("none", datetime(y, m, dd, h))
    self.assertEqual(d(2026, 12, 1)["season"], "christmas")
    self.assertEqual(d(2027, 1, 6)["season"], "christmas")
    self.assertIsNone(d(2027, 1, 7))
    self.assertEqual(d(2027, 3, 21)["season"], "easter")           # Palm Sunday
    self.assertEqual(d(2027, 4, 4)["season"], "easter")            # the Sunday after Easter
    self.assertIsNone(d(2027, 4, 5))
    self.assertEqual(d(2027, 3, 26)["feast"], "good_friday")
    self.assertEqual([s["id"] for s in churchyear.slots("none")], ["christmas", "easter"])

def test_every_tradition_covers_three_years(self):
    for t, _ in churchyear.TRADITIONS:
        if t == "none":
            continue
        for offset in range(3 * 366):
            when = datetime(2026, 1, 1, 10) + timedelta(days=offset)
            self.assertIsNotNone(churchyear.day(t, when), f"{t} {when:%Y-%m-%d}")
```

- [ ] **Step 2: Run** `python -m unittest tests.test_churchyear -v` — the new tests fail.
- [ ] **Step 3: Implement** the tables for each tradition in `churchyear.py` (Catholic US Epiphany: the Sunday Jan 2–8; Baptism the next Sunday, or the Monday after when Epiphany is Jan 7 or 8; Orthodox `old`: fixed feasts 13 days later; Orthodox seasons: Nativity Fast Nov 15–Dec 24, Nativity Dec 25–Jan 5, Theophany Jan 6 to the day before the Triodion's Clean Monday, Great Lent Clean Monday to Lazarus Saturday, Holy Week, Pascha to the day before Pentecost, after Pentecost).
- [ ] **Step 4: Run** `python -m unittest tests.test_churchyear -v` — all pass.
- [ ] **Step 5: Commit** `git commit -am "Church year: one-year Lutheran, Catholic, RCL family, Orthodox, no calendar"` (add the test file too).

---

### Task 3: `{season}` and `{feast}` in titles and descriptions

Spec §8.

**Files:**
- Modify: `titles.py`, `engine.py` (`text_for`)
- Test: `tests/test_churchyear.py` (a `TitlesChurchTest` class) and `tests/test_core.py` (`EngineTest`)

**Interfaces:**
- Consumes: `churchyear.day`
- Produces:
  - `titles.CHURCH_VARIABLES = ["season", "feast"]`
  - `titles.render(template, when, date_format, clock, more)` fills `{season}`/`{feast}` from `more["season"]`/`more["feast"]` **only when those keys are present** (a missing key leaves the braces as typed).
  - `engine.church_day(store, when: datetime) -> dict | None` = `churchyear.day(settings["church_year"]["tradition"], when, settings["church_year"]["orthodox_calendar"])`, `None` when no tradition is set.

- [ ] **Step 1: Failing tests:**

```python
# TitlesChurchTest
def test_fills_when_given_and_keeps_braces_otherwise(self):
    when = datetime(2026, 12, 13, 9)
    self.assertEqual(titles.render("{feast} - {date}", when, more={"season": "Advent", "feast": "Third Sunday in Advent"}),
                     "Third Sunday in Advent - December 13, 2026")
    self.assertEqual(titles.render("{season}", when), "{season}")

# EngineTest (tests/test_core.py)
def test_church_year_words_in_the_title(self):
    self.store.settings["church_year"] = {"tradition": "lutheran3", "orthodox_calendar": "new"}
    self.store.schedules[0]["title"] = "{feast} {date}"
    title, _, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 13, 8))
    self.assertEqual(title, "Third Sunday in Advent December 13, 2026")   # spaces collapsed
    title, _, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 16, 8))
    self.assertEqual(title, "December 16, 2026")                          # empty feast, no double space
    self.store.settings["church_year"]["tradition"] = ""
    title, _, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 13, 8))
    self.assertEqual(title, "{feast} December 13, 2026")
```

- [ ] **Step 2: Run** `python -m unittest tests.test_churchyear tests.test_core -v` — fail.
- [ ] **Step 3: Implement.** Add `"church_year": {"tradition": "", "orthodox_calendar": "new", "thumbnails": {}, "banners": {}, "banner_everyday": "", "banner_channels": []}` to `store.DEFAULT_SETTINGS` (and make `Store._whole` fill missing keys of a saved `church_year` from that default). In `text_for`, when `church_day` gives a day, put `season=day["season_name"]`, `feast=day["name"]` in `more`. Descriptions: collapse only runs of spaces on one line, keep newlines.
- [ ] **Step 4: Run** the same command — pass.
- [ ] **Step 5: Commit** `git commit -am "{season} and {feast} in titles and descriptions"`.

---

### Task 4: Picture store and backups

Spec §3 (picture rules), §4.

**Files:**
- Create: `pictures.py`
- Modify: `store.py` (`backup`, `restore`)
- Test: `tests/test_pictures.py`

**Interfaces:**
- Produces:
  - `pictures.folder() -> str` = `os.path.join(paths.data_dir(), "pictures")` (created on demand)
  - `pictures.add(path: str) -> str` copies the file in as `<sha256>.<ext>` (ext lower-cased, `.jpeg` → `.jpg`) and returns that name; adding the same bytes twice returns the same name and keeps one file.
  - `pictures.path(name: str) -> str` (absolute; `""` for `""`) and `pictures.exists(name) -> bool`.
  - `pictures.problem(path: str, kind: str) -> str` — `kind` `"thumbnail"` uses `youtube.thumbnail_problem`; `"banner"`: not JPG/PNG → "A banner must be a JPG or PNG picture."; > 6 MB → "The banner picture is larger than 6 MB, the most YouTube accepts."; size read with `QImageReader(path).size()`: smaller than 2048×1152 → "The banner must be at least 2048 × 1152 pixels; this one is W × H."; not 16:9 (|w/h − 16/9| > 0.01) → "The banner must be 16:9, such as 2560 × 1440; this one is W × H."
  - `pictures.used(settings: dict) -> set[str]` (every name in `church_year` thumbnails, banners, everyday) and `pictures.tidy(settings) -> None` deletes files in the folder not in `used`.
  - `pictures.pack(settings) -> dict[str, str]` (name → base64) and `pictures.unpack(data: dict) -> None` (writes them, skipping names that are not `<64 hex>.<jpg|png>`).
  - `Store.backup` writes `"pictures": pictures.pack(self.data["settings"])` next to `"data"`; `Store.restore` calls `pictures.unpack(saved.get("pictures") or {})` and returns `list[str]` of slot ids whose picture is missing afterwards (empty list for an old backup with no church year).

- [ ] **Step 1: Failing tests** (`tests/test_pictures.py`, data dir set to a temp folder with `STREAM_SCHEDULER_DATA_DIR` in `setUp`; build test images with `QImage(w, h, QImage.Format_RGB32)` + `.save(path)`):

```python
def test_add_dedupes_and_survives_the_original_moving(self):
    a = pictures.add(self.png(1280, 720))
    self.assertEqual(pictures.add(self.png(1280, 720)), a)       # same bytes, one file
    self.assertRegex(a, r"^[0-9a-f]{64}\.png$")
    os.remove(self.last_png)
    self.assertTrue(pictures.exists(a))

def test_banner_rules(self):
    self.assertEqual(pictures.problem(self.png(2560, 1440), "banner"), "")
    self.assertIn("at least 2048 × 1152", pictures.problem(self.png(1920, 1080), "banner"))
    self.assertIn("16:9", pictures.problem(self.png(2560, 1600), "banner"))
    self.assertIn("JPG or PNG", pictures.problem(self.gif(), "banner"))

def test_tidy_keeps_only_used(self):
    keep, drop = pictures.add(self.png(1280, 720)), pictures.add(self.png(1281, 720))
    settings = {"church_year": {"thumbnails": {"advent": keep}, "banners": {}, "banner_everyday": ""}}
    pictures.tidy(settings)
    self.assertTrue(pictures.exists(keep)); self.assertFalse(pictures.exists(drop))

def test_backup_round_trip_and_old_backup(self):
    store = Store(os.path.join(self.dir, "config.json"))
    name = pictures.add(self.png(1280, 720))
    store.settings["church_year"]["thumbnails"]["advent"] = name
    store.backup(os.path.join(self.dir, "b.json"))
    os.remove(pictures.path(name))
    self.assertEqual(store.restore(os.path.join(self.dir, "b.json")), [])
    self.assertTrue(pictures.exists(name))
    old = {"backup_of": paths.APP_NAME, "data": {"settings": {}}}
    json.dump(old, open(os.path.join(self.dir, "old.json"), "w"))
    self.assertEqual(store.restore(os.path.join(self.dir, "old.json")), [])

def test_backup_missing_a_picture_names_the_slot(self):
    ...  # backup with church_year thumbnails {"lent": "<64 hex>.png"} and "pictures": {} → restore returns ["lent"]

def test_unpack_refuses_odd_names(self):
    pictures.unpack({"../evil.png": "AAAA"})
    self.assertFalse(os.path.exists(os.path.join(pictures.folder(), "..", "evil.png")))
```

- [ ] **Step 2: Run** `python -m unittest tests.test_pictures -v` — fail.
- [ ] **Step 3: Implement** `pictures.py` and the `store.py` changes. `restore` keeps its current errors; the Settings page's Restore message (Task 8) uses the returned list.
- [ ] **Step 4: Run** `python -m unittest discover tests -v` — all pass.
- [ ] **Step 5: Commit** `git add pictures.py store.py tests/test_pictures.py && git commit -m "Season pictures kept in the app's folder and in backups"`.

---

### Task 5: Which picture a stream gets, and re-sending a changed one

Spec §5, §11 (engine side).

**Files:**
- Modify: `engine.py` (`upcoming`, `create`, `run_due`, `preview`, new functions)
- Test: `tests/test_core.py` (new class `ChurchPictureTest(Base)`)

**Interfaces:**
- Consumes: `engine.church_day` (Task 3), `pictures.path/exists` (Task 4)
- Produces:
  - `engine.follows_church_year(schedule: dict, date_key: str) -> bool` — per-stream `overrides[date]["church_year"]` if present, else `schedule.get("follow_church_year", False)`.
  - `engine.picture_for(store, schedule, when) -> dict` → `{"path": str, "why": str, "day": dict | None}`. `why` is one of: `"Chosen for this stream"`, `"<Feast name> picture"`, `"<Season name> picture"`, `"No <Season name> picture: the schedule's own"`, `"The schedule's own"`, `"YouTube's own picture"`. A slot naming a file that is not there counts as empty and `why` ends with `" (the <Season/Feast> picture is missing)"`.
  - `upcoming()` items gain `"church": dict | None` and `"picture_why": str`; `"thumbnail"` becomes `picture_for(...)["path"]`.
  - A created YouTube entry gains `"picture": <path sent>`.
  - `engine.refresh_pictures(store, vault, now=None) -> list[dict]` — for each upcoming item with a created YouTube entry that **has** a `"picture"` key different from the item's current picture: call `youtube.dress(token, remote_id, title, description, {"thumbnail": path})`, update `entry["picture"]`, note any failure in `entry["note"]`; returns the entries touched. Called at the end of `run_due`.
  - `preview()` YouTube lines: `("Thumbnail", why + (": " + basename if path else ""))`, and each stream dict gains `"picture": path`.

- [ ] **Step 1: Failing tests** (in `ChurchPictureTest`, `setUp` sets tradition `lutheran3`, adds pictures via `pictures.add` of small PNGs, and `follow_church_year=True` on the schedule):

```python
def test_order_of_choice(self):
    s = self.store.schedules[0]; cy = self.store.settings["church_year"]
    cy["thumbnails"].update(advent=self.advent, christmas_eve=self.eve)
    s["thumbnail"] = self.own
    when = datetime(2026, 12, 13, 8)
    self.assertEqual(engine.picture_for(self.store, s, when)["why"], "Advent picture")
    s["overrides"]["2026-12-13"] = {"thumbnail": self.other}
    self.assertEqual(engine.picture_for(self.store, s, when)["path"], self.other)
    s["overrides"]["2026-12-13"] = {"church_year": False}
    self.assertEqual(engine.picture_for(self.store, s, when)["path"], self.own)
    eve = datetime(2026, 12, 24, 18)
    self.assertEqual(engine.picture_for(self.store, s, eve)["why"], "Christmas Eve picture")
    del cy["thumbnails"]["christmas_eve"]
    self.assertEqual(engine.picture_for(self.store, s, eve)["why"], "No Christmas picture: the schedule's own")

def test_existing_schedules_do_not_change(self):
    s = self.store.schedules[0]; s.pop("follow_church_year")
    self.store.settings["church_year"]["thumbnails"]["advent"] = self.advent
    self.assertEqual(engine.picture_for(self.store, s, datetime(2026, 12, 13, 8))["why"], "YouTube's own picture")

def test_missing_file_falls_back(self):
    self.store.settings["church_year"]["thumbnails"]["advent"] = "0" * 64 + ".png"
    got = engine.picture_for(self.store, self.store.schedules[0], datetime(2026, 12, 13, 8))
    self.assertEqual(got["path"], "")
    self.assertTrue(got["why"].endswith("(the Advent picture is missing)"))

def test_time_change_crosses_the_evening_line(self):
    s = self.store.schedules[0]; s["weekdays"] = [5]          # Saturdays
    s["overrides"]["2026-11-28"] = {"time": "17:00"}
    self.store.settings["church_year"]["thumbnails"].update(advent=self.advent, pentecost=self.green)
    item = engine.find(self.store, "s1", "2026-11-28", now=datetime(2026, 11, 20, 9))
    self.assertEqual(item["church"]["season"], "advent")
    self.assertEqual(item["thumbnail"], pictures.path(self.advent))

def test_changed_picture_is_sent_again_old_entries_left_alone(self):
    # created with the Advent picture → entry["picture"] set; change the Advent slot;
    # engine.run_due() → exactly one POST to "thumbnails/set" and entry["picture"] is the new path.
    # An entry without "picture" (made before this feature) → no thumbnails/set call.
    ...
```

- [ ] **Step 2: Run** `python -m unittest tests.test_core -v` — fail.
- [ ] **Step 3: Implement** in `engine.py` as specified; `create()` stores `entry["picture"] = item.get("thumbnail", "")` for YouTube on success; FakeNet route `("thumbnails/set", 200, {})` added to `OK_ROUTES`.
- [ ] **Step 4: Run** `python -m unittest discover tests -v` — pass.
- [ ] **Step 5: Commit** `git commit -am "Each stream gets its season's or feast day's picture; changed pictures are sent again"`.

---

### Task 6: The channel banner

Spec §7.

**Files:**
- Modify: `youtube.py`, `engine.py`, `mainwindow.py` (call it in `background`), `app.py` (`--run` path), `notify.py` (`report_entries` handles kind `"banner"`), `mainwindow.py`/`dialogs.py` `KIND_NAMES` gain `"banner": "Channel banner"`
- Test: `tests/test_core.py` (new class `BannerTest(Base)`)

**Interfaces:**
- Produces:
  - `youtube.upload_banner(token, path) -> str` — `POST {UPLOAD}/channelBanners/insert` with `raw=(bytes, type)`, returns the answer's `"url"`.
  - `youtube.current_banner(token) -> tuple[str, dict]` — `GET {API}/channels part=brandingSettings mine=true` → `(channel_id, brandingSettings)`.
  - `youtube.point_banner(token, url) -> None` — reads `current_banner`, sets `branding.setdefault("image", {})["bannerExternalUrl"] = url`, `PUT {API}/channels part=brandingSettings` with `{"id": channel_id, "brandingSettings": branding}` (the whole thing, so description and keywords are kept).
  - `engine.banner_due(store, vault, now=None) -> list[dict]` — history entries made (kind `"banner"`, `schedule_id ""`, `date` = season's first day, `when` = now, `title` = "<Season> banner", `destination_*` of the channel, `status` created/failed, `note`). Rules, per YouTube destination:
    - **on** (tradition set and destination id in `banner_channels`): wanted = season-of-today's banner, else everyday, else nothing. Key = `f"{season_id}:{first_day}:{picture}"`. If key ≠ `dest["banner_last"]`: first time ever, save `dest["banner_original"] = current bannerExternalUrl or ""`; upload + point; set `banner_last = key`. Skip a destination whose last failed attempt is within `RETRY_AFTER`.
    - **off** (not on, and `dest` has `banner_last`): if `banner_original` → `point_banner(token, banner_original)` (no upload), entry title "Original banner put back"; else entry status created with note "The channel had no banner before; YouTube cannot remove one, so the last one stays."; then drop `banner_last` and `banner_original`.
  - Called from `MainWindow.background` and `app.py --run` after `run_due`, inside the same try-so-it-never-stops-scheduling pattern; its entries are passed to `notify.after` with the rest (failed ones alerted once by the existing `report_entries`).

- [ ] **Step 1: Failing tests:**

```python
def test_sets_once_per_season_and_keeps_branding(self):
    # routes: channelBanners/insert → {"url": "https://yt/b1"}; GET channels → {"items":[{"id":"UC1","brandingSettings":
    #   {"channel":{"description":"Our church","keywords":"faith"},"image":{"bannerExternalUrl":"https://yt/orig"}}}]};
    # PUT channels → {}.  Advent banner set, banner_channels=["yt"].
    made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
    self.assertEqual([e["status"] for e in made], ["created"])
    put = next(c for c in self.net.calls if c["method"] == "PUT" and "/channels" in c["url"])
    sent = json.loads(put["data"])["brandingSettings"]
    self.assertEqual(sent["channel"], {"description": "Our church", "keywords": "faith"})
    self.assertEqual(sent["image"]["bannerExternalUrl"], "https://yt/b1")
    self.assertEqual(self.store.destination("yt")["banner_original"], "https://yt/orig")
    self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 12, 6, 9)), [])

def test_everyday_then_leave_alone(self):
    # no Christmas banner, everyday set → everyday is sent on Dec 25; with neither → nothing sent

def test_turning_off_puts_the_original_back_without_upload(self):
    # after a set, banner_channels=[] → one PUT with bannerExternalUrl "https://yt/orig", no channelBanners/insert,
    # banner_last and banner_original gone. Same when tradition is set to "".

def test_refused_is_reported_and_retried_later(self):
    # channelBanners/insert → 403 {"error":{"message":"The channel is not verified.","errors":[{"reason":"forbidden"}]}}
    made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
    self.assertEqual(made[0]["status"], "failed"); self.assertIn("not verified", made[0]["note"])
    self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 10)), [])   # waits
    self.assertEqual(len(engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 25))), 1)
```

- [ ] **Step 2: Run** `python -m unittest tests.test_core -v` — fail.
- [ ] **Step 3: Implement** as specified. History page and tray message must show banner entries without error (check `KIND_NAMES` lookups in `mainwindow.py` and `notify._line`).
- [ ] **Step 4: Run** `python -m unittest discover tests -v` and `QT_QPA_PLATFORM=offscreen python app.py --uitest` — pass.
- [ ] **Step 5: Commit** `git commit -am "The channel banner follows the season, and goes back when switched off"`.

---

### Task 7: Missing-picture alert

Spec §10.

**Files:**
- Modify: `notify.py` (new `report_pictures`, called in `after()`; a new event switch `pictures` on the Alerts page defaulting on, next to the existing ones)
- Test: `tests/test_more.py` (where alert tests live)

**Interfaces:**
- Produces: `notify.report_pictures(store, vault, now) -> None`. Once per key via `_once`:
  - `f"picture:{schedule_id}:{date}"` — an upcoming stream within 14 days, following the church year, whose `picture_why` starts with `"No "` (its season has no picture) → title "A season has no picture yet", text "<title> (<short day>) is in <Season>, which has no picture. It will use the schedule's own. Add one in Settings → Church year."
  - `f"banner:{season_id}:{first_day}"` — banner on for any channel, a season starting within 14 days, neither it nor everyday has a banner → "The <Season> banner is missing", "<Season> starts <date>. Without a banner picture for it, the channel keeps its current banner."
  - A feast without its own picture whose season has one is **not** alerted.

- [ ] **Step 1: Failing tests:** one per rule above, plus "a feast falling back to a season picture is not alerted" and "the same occasion is told once".
- [ ] **Step 2: Run** `python -m unittest tests.test_more -v` — fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m unittest discover tests -v` — pass.
- [ ] **Step 5: Commit** `git commit -am "Alert when a coming season has no picture"`.

---

### Task 8: Settings → Church year

Spec §3.

**Files:**
- Create: `churchui.py` (the section widget and the denomination chooser, shared with Task 11)
- Modify: `mainwindow.py` (`SettingsPage.fill` adds the section after "Look"; `restore()` message names missing pictures from `Store.restore`'s list)
- Test: `tests/test_churchui.py` (offscreen Qt: `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")`, `ui.start_app`)

**Interfaces:**
- Consumes: `churchyear.TRADITIONS/slots/seasons`, `pictures.*`
- Produces:
  - `churchui.TraditionPicker(QWidget)` — a combo of `TRADITIONS` plus "Not set", and the Orthodox *New calendar / Old calendar* segments shown only for `orthodox`; `value() -> tuple[str, str]`; signal `changed`.
  - `churchui.ChurchYearSection(QWidget)(store, on_change: Callable[[], None])` — the picker, the banner switch (one switch; with more than one YouTube destination a tick box per channel), the slot table (seasons as rows, feasts folded under them, closed by default; each cell: preview 64×36, Choose…, ✕; empty-cell wording exactly as the spec), and the "This year" line (`seasons()` for today → today + 365, formatted `Advent Nov 29 – Dec 24`). Saves to `store.settings["church_year"]`, calls `pictures.tidy`, `store.save()`, `on_change()`.
  - `churchui.drop_on_change(old: str, new: str, settings) -> list[str]` — names of slots holding a picture that `new` does not have (pure function, tested without windows).

- [ ] **Step 1: Failing tests:**

```python
def test_changing_tradition_keeps_shared_slots(self):
    cy = {"thumbnails": {"advent": "a.png", "reformation": "r.png"}, "banners": {"advent": "b.png"}}
    self.assertEqual(churchui.drop_on_change("lutheran3", "catholic", {"church_year": cy}), ["Reformation"])

def test_section_builds_and_saves(self):
    section = churchui.ChurchYearSection(self.store, lambda: None)
    section.picker.set_value("lutheran3", "new")
    self.assertEqual(self.store.settings["church_year"]["tradition"], "lutheran3")
    section.choose("advent", "thumbnail", self.png(1280, 720))        # the slot's file-dialog result
    self.assertRegex(self.store.settings["church_year"]["thumbnails"]["advent"], r"\.png$")
    self.assertEqual(section.choose("advent", "banner", self.png(1280, 720)),
                     pictures.problem(self.last_png, "banner"))       # refused, with the reason shown

def test_empty_feast_says_what_it_uses(self):
    section = churchui.ChurchYearSection(self.store, lambda: None)
    section.picker.set_value("lutheran3", "new")
    self.assertEqual(section.cell_text("christmas_day", "thumbnail"), "Uses Christmas's picture")
    self.assertEqual(section.cell_text("lent", "banner"), "Banner stays as it is")
```

- [ ] **Step 2: Run** `python -m unittest tests.test_churchui -v` — fail.
- [ ] **Step 3: Implement** with the existing `ui` helpers (`ui.label`, `ui.button`, `ui.Switch`, `ui.Segments`, `ui.ask` for the drop confirmation: "These pictures are not used by <new label> and will be removed: <names>. Go on?").
- [ ] **Step 4: Run** `python -m unittest discover tests -v` and `QT_QPA_PLATFORM=offscreen python app.py --uitest` — pass.
- [ ] **Step 5: Commit** `git add churchui.py mainwindow.py tests/test_churchui.py && git commit -m "Settings: Church year, with a picture for each season and feast day"`.

---

### Task 9: Schedule window, stream window, preview

Spec §6, §8 (buttons), §11.

**Files:**
- Modify: `dialogs.py` (`ScheduleDialog`, `OverrideDialog`, `PreviewDialog`, `variable_row`)
- Test: `tests/test_churchui.py`

**Interfaces:**
- Consumes: `engine.follows_church_year`, `engine.picture_for`, `engine.church_day`, `titles.CHURCH_VARIABLES`
- Produces:
  - `ScheduleDialog.church: ui.Switch` saved as `schedule["follow_church_year"]` (new schedule: on when a tradition is set; switch disabled with the text "Choose your church's calendar in Settings first." when none). Help line under it, exact text from spec §6.
  - `OverrideDialog.church: ui.Switch` starting at `engine.follows_church_year(schedule, date)`; saved as `result["church_year"]` only when it differs from the schedule's; the line under it is `f"{day['name'] or day['season_name']} · {picture_why}"`; "Use the schedule's own again" also shows when `"church_year"` is in the override.
  - `variable_row(target, church=False)` adds a third row "Church:" with `{season}` `{feast}` when `church` is true (callers pass `bool(store.settings["church_year"]["tradition"])`).
  - `PreviewDialog`: for a YouTube destination, a 160×90 picture (`QPixmap(path).scaled(..., Qt.KeepAspectRatio, Qt.SmoothTransformation)`) above the lines when `stream["picture"]`.

- [ ] **Step 1: Failing tests:**

```python
def test_new_schedule_follows_when_tradition_set(self):
    self.store.settings["church_year"]["tradition"] = "lutheran3"
    self.assertTrue(dialogs.ScheduleDialog(None, self.store).value()["follow_church_year"])

def test_existing_schedule_keeps_off(self):
    self.store.settings["church_year"]["tradition"] = "lutheran3"
    self.assertFalse(dialogs.ScheduleDialog(None, self.store, sunday_schedule()).value()["follow_church_year"])

def test_stream_switch_saved_only_when_different(self):
    # OverrideDialog on an item of a schedule with follow_church_year True: flip off, save → result["church_year"] is False;
    # leave it, save → "church_year" not in result
```

- [ ] **Step 2: Run** `python -m unittest tests.test_churchui -v` — fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m unittest discover tests -v` and `QT_QPA_PLATFORM=offscreen python app.py --uitest` — pass.
- [ ] **Step 5: Commit** `git commit -am "Follow the church year per schedule and per stream; pictures in the preview"`.

---

### Task 10: Season tag on Upcoming

Spec §9.

**Files:**
- Modify: `mainwindow.py` (`UpcomingPage.stream_card`)
- Test: `tests/test_churchui.py`

**Interfaces:**
- Consumes: upcoming items' `"church"` and `"picture_why"` (Task 5)
- Produces: `mainwindow.church_tag(item) -> str` — `""` when `item["church"]` is None; else `day["name"] or day["season_name"]`, followed by `"  ·  " + picture_why` when the stream follows the church year. Shown as a `ui.chip` (kind `"warn"` when `picture_why` contains "missing" or starts with "No ") before the destination chips.

- [ ] **Step 1: Failing test:** `church_tag` for (a) no tradition → `""`; (b) Advent 3 following, Advent picture set → `"Third Sunday in Advent  ·  Advent picture"`; (c) not following → `"Third Sunday in Advent"`.
- [ ] **Step 2: Run** — fail. **Step 3: Implement.** **Step 4: Run** all tests + uitest — pass.
- [ ] **Step 5: Commit** `git commit -am "Upcoming shows each stream's day in the church year and its picture"`.

---

### Task 11: First-run welcome

Spec §2.

**Files:**
- Modify: `churchui.py` (`WelcomeDialog`), `mainwindow.py` (shown once from `MainWindow.__init__` via `QTimer.singleShot(0, ...)` when `background` is true and `"welcomed"` is not in settings), `app.py` (`uitest` builds and grabs each page of `WelcomeDialog`)
- Test: `tests/test_churchui.py`

**Interfaces:**
- Produces: `churchui.WelcomeDialog(wizards.Wizard)(parent, store, open_youtube: Callable[[], None])` with three steps: "Welcome", "Your church's calendar" (a `TraditionPicker`; Next allowed with "Not set"; text "You can change this any time in Settings → Church year."), "Next steps" ("Connect a YouTube channel" button calling `open_youtube`, shown only without a YouTube destination; a line pointing to Settings → Church year for pictures). `finish()` saves the tradition and sets `settings["welcomed"] = True`; `reject()` also sets `welcomed`.
- `mainwindow.should_welcome(store) -> bool` = `"welcomed" not in store.settings`.

- [ ] **Step 1: Failing tests:** `should_welcome` true on a fresh store and after a restore of an old backup, false after `WelcomeDialog.finish()` and after `reject()`; finishing with Lutheran three-year saves `church_year["tradition"] == "lutheran3"`.
- [ ] **Step 2: Run** — fail. **Step 3: Implement.** **Step 4: Run** all tests + uitest — pass.
- [ ] **Step 5: Commit** `git commit -am "A welcome window on first start, with the church's calendar"`.

---

### Task 12: Demo, screenshots and the words around the feature

**Files:**
- Modify: `demo.py` (tradition `lutheran3`, one schedule following the church year, two generated season pictures), `tools/screenshots.py` (Settings → Church year and the welcome window), `README.md` ("What it does" bullet: *Church year pictures*; Install section untouched), `docs/index.html` (one feature line), release notes file if the repo has one for the next version.

- [ ] **Step 1:** Make the changes.
- [ ] **Step 2: Run** `python -m unittest discover tests -v`, `QT_QPA_PLATFORM=offscreen python app.py --uitest` and `QT_QPA_PLATFORM=offscreen python tools/screenshots.py` — all succeed.
- [ ] **Step 3: Commit** `git commit -am "Church year pictures in the demo, screenshots and README"`.
