"""Tests of everything but the windows. Run: python -m unittest discover tests"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from PySide6.QtGui import QImage

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine
import pictures
import facebook
import net
import recurrence
import titles
import youtube
from store import Store
from vault import MemoryVault, Vault, VaultError


class FakeNet:
    """Stands in for net.send: records every request and answers from a list of (address part, status,
    json). A part may start with a method: "GET liveBroadcasts" answers only GET requests."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"method": method, "url": url, "headers": headers, "data": data})
        for part, status, payload in self.routes:
            wanted, _, part = part.rpartition(" ")
            if part in url and wanted in ("", method):
                return status, json.dumps(payload).encode()
        raise AssertionError("unexpected request: " + url)


OK_ROUTES = [
    ("GET liveBroadcasts", 200, {"items": [{"id": "yt123", "snippet": {}}]}),
    ("PUT liveBroadcasts", 200, {"id": "yt123"}),
    ("oauth2.googleapis.com/token", 200, {"access_token": "ya29.access"}),
    ("liveBroadcasts/bind", 200, {"id": "yt123"}),
    ("thumbnails/set", 200, {}),
    ("liveBroadcasts", 200, {"id": "yt123"}),
    ("/live_videos", 200, {"id": "fb456"}),
    ("fb456", 200, {"permalink_url": "/page/videos/fb456"}),
]


def sunday_schedule(**more):
    return {"id": "s1", "name": "Sunday Service", "enabled": True, "weekdays": [6], "time": "08:00",
            "lead_days": 1, "create_time": "09:00", "title": "Sunday Service - {date}",
            "description": "Join us on {weekday}.", "date_format": "long", "destinations": ["yt", "fb"],
            "overrides": {}, **more}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = Store(os.path.join(self.dir.name, "config.json"))
        self.store.destinations.extend([
            {"id": "yt", "kind": "youtube", "name": "Our channel", "account_id": "UC1", "client_id": "cid",
             "options": {"privacy": "unlisted", "stream_id": "key1"}},
            {"id": "fb", "kind": "facebook", "name": "Our Page", "account_id": "999", "options": {}}])
        self.store.schedules.append(sunday_schedule())
        self.vault = MemoryVault()
        self.vault.set("yt", "client_secret", "SECRET-CLIENT")
        self.vault.set("yt", "refresh_token", "SECRET-REFRESH")
        self.vault.set("fb", "page_token", "SECRET-PAGE")
        self.net = FakeNet(OK_ROUTES)
        enabled = engine.ENABLED   # the Facebook code is kept and tested, though the app has it switched off
        engine.ENABLED = enabled | {"facebook"}
        self.addCleanup(setattr, engine, "ENABLED", enabled)
        real = net.send
        net.send = self.net
        self.addCleanup(setattr, net, "send", real)


class TitlesTest(unittest.TestCase):
    def test_the_users_example(self):
        when = datetime(2027, 11, 15, 8, 0)
        self.assertEqual(titles.render("Service - {date}", when), "Service - November 15, 2027")
        self.assertEqual(titles.render("{weekday} {month} {day} {year} {time}", when), "Monday November 15 2027 8:00 AM")
        self.assertEqual(titles.render("{date}", when, "iso"), "2027-11-15")
        self.assertEqual(titles.render("{date}", when, "eu"), "15/11/2027")
        self.assertEqual(titles.render("{time}", datetime(2027, 1, 1, 18, 5), clock="24"), "18:05")
        self.assertEqual(titles.render("{time}", datetime(2027, 1, 1, 0, 5)), "12:05 AM")

    def test_unknown_names_stay(self):
        self.assertEqual(titles.render("{Date} {speaker} {}", datetime(2027, 1, 3)), "January 3, 2027 {speaker} {}")

    def test_problems(self):
        self.assertEqual(titles.problems("Fine", "Also fine"), [])
        self.assertEqual(len(titles.problems("x" * 101)), 1)
        self.assertEqual(len(titles.problems("a <b>")), 1)
        self.assertEqual(len(titles.problems("  ")), 1)


class RecurrenceTest(unittest.TestCase):
    def test_every_sunday_created_on_saturday(self):
        s = sunday_schedule()
        found = recurrence.occurrences(s, datetime(2027, 11, 8, 12, 0), datetime(2027, 11, 30))
        self.assertEqual(found, [datetime(2027, 11, 14, 8), datetime(2027, 11, 21, 8), datetime(2027, 11, 28, 8)])
        self.assertEqual(recurrence.create_at(s, found[0]), datetime(2027, 11, 13, 9, 0))
        self.assertEqual(recurrence.create_at(s, found[0]).weekday(), 5)

    def test_the_same_day_counts_only_before_the_time(self):
        s = sunday_schedule()
        self.assertEqual(len(recurrence.occurrences(s, datetime(2027, 11, 14, 7, 59), datetime(2027, 11, 14, 23))), 1)
        self.assertEqual(len(recurrence.occurrences(s, datetime(2027, 11, 14, 8, 0), datetime(2027, 11, 14, 23))), 0)

    def test_lead_is_kept_within_facebooks_week(self):
        self.assertEqual(recurrence.create_at(sunday_schedule(lead_days=30), datetime(2027, 11, 14, 8)).day, 8)

    def test_describe(self):
        self.assertEqual(recurrence.describe(sunday_schedule()),
                         "Every Sunday at 8:00 AM · created 1 day before at 9:00 AM")
        self.assertIn("Wednesday and Sunday", recurrence.describe(sunday_schedule(weekdays=[2, 6])))

    def test_to_utc_is_the_same_moment(self):
        local = datetime(2027, 11, 14, 8, 0)
        self.assertEqual(recurrence.to_utc(local).timestamp(), local.timestamp())
        self.assertEqual(recurrence.to_utc(local).tzinfo, timezone.utc)


class EngineTest(Base):
    def test_church_year_words_in_the_title(self):
        self.store.settings["church_year"] = {"tradition": "lutheran3", "orthodox_calendar": "new"}
        self.store.schedules[0]["title"] = "{feast} {date}"
        title, _, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 13, 8))
        self.assertEqual(title, "Third Sunday in Advent December 13, 2026")
        title, _, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 16, 8))
        self.assertEqual(title, "December 16, 2026")
        self.store.settings["church_year"]["tradition"] = ""
        title, _, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 13, 8))
        self.assertEqual(title, "{feast} December 13, 2026")

    def test_description_keeps_newlines_when_feast_is_empty(self):
        self.store.settings["church_year"] = {"tradition": "lutheran3", "orthodox_calendar": "new"}
        self.store.schedules[0]["description"] = "{season} {feast} today.\n\nJoin us at church."
        _, desc, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 16, 8))
        self.assertEqual(desc, "Advent today.\n\nJoin us at church.")

    def test_description_without_church_words_is_untouched(self):
        self.store.settings["church_year"] = {"tradition": "lutheran3", "orthodox_calendar": "new"}
        self.store.schedules[0]["description"] = "Join  us\non {weekday}."
        _, desc, _ = engine.text_for(self.store, self.store.schedules[0], datetime(2026, 12, 16, 8))
        self.assertEqual(desc, "Join  us\non Wednesday.")

    def test_church_year_settings_are_not_shared_between_stores(self):
        self.assertIsNot(Store._whole({}, "x")["settings"]["church_year"],
                         Store._whole({}, "x")["settings"]["church_year"])
        self.assertEqual(Store._whole({"settings": {"church_year": {"tradition": "x"}}}, "x")
                         ["settings"]["church_year"]["orthodox_calendar"], "new")

    def test_nothing_before_saturday_morning(self):
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 8, 59)), [])
        self.assertEqual(self.net.calls, [])

    def test_saturday_creates_both_once(self):
        now = datetime(2027, 11, 13, 9, 0)
        done = engine.run_due(self.store, self.vault, now)
        self.assertEqual([(e["kind"], e["status"], e["title"]) for e in done], [
            ("youtube", "created", "Sunday Service - November 14, 2027"),
            ("facebook", "created", "Sunday Service - November 14, 2027")])
        self.assertEqual(done[0]["url"], "https://www.youtube.com/watch?v=yt123")
        self.assertEqual(done[1]["url"], "https://www.facebook.com/page/videos/fb456")
        calls = len(self.net.calls)
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 1)), [])
        self.assertEqual(engine.run_due(Store(self.store.path), self.vault, datetime(2027, 11, 13, 23, 0)), [])
        self.assertEqual(len(self.net.calls), calls)  # also after the app starts again: no second stream

    def test_what_the_platforms_are_sent(self):
        engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        by = lambda part: next(c for c in self.net.calls if part in c["url"])
        start = recurrence.to_utc(datetime(2027, 11, 14, 8, 0))
        insert = by("liveBroadcasts?")
        body = json.loads(insert["data"])
        self.assertEqual(body["snippet"], {"title": "Sunday Service - November 14, 2027",
                                           "description": "Join us on Sunday.",
                                           "scheduledStartTime": start.strftime("%Y-%m-%dT%H:%M:%SZ")})
        self.assertEqual(body["status"], {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False})
        self.assertEqual(insert["headers"]["Authorization"], "Bearer ya29.access")
        self.assertIn("streamId=key1", by("liveBroadcasts/bind")["url"])
        live = by("/999/live_videos")
        form = dict(urllib.parse.parse_qsl(live["data"].decode()))
        self.assertEqual(form["status"], "UNPUBLISHED")
        self.assertEqual(form["description"], "Join us on Sunday.")
        self.assertEqual(json.loads(form["event_params"]), {"start_time": int(start.timestamp())})
        self.assertEqual(live["headers"]["Authorization"], "Bearer SECRET-PAGE")

    def test_no_secret_in_an_address_or_in_the_file(self):
        engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        for call in self.net.calls:
            self.assertNotIn("SECRET", call["url"])
            self.assertNotIn("ya29", call["url"])
        with open(self.store.path, encoding="utf-8") as fh:
            saved = fh.read()
        self.assertNotIn("SECRET", saved)
        self.assertNotIn("ya29", saved)

    def test_catches_up_when_the_app_was_closed(self):
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 14, 7, 0))  # Sunday, an hour before
        self.assertEqual([e["status"] for e in done], ["created", "created"])

    def test_too_late_is_left_alone(self):
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 14, 7, 55)), [])

    def test_one_fails_the_other_goes_on_and_is_retried_later(self):
        self.net.routes = [("/live_videos", 400, {"error": {"message": "(#200) Permissions error", "code": 200}})] \
            + OK_ROUTES
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual([e["status"] for e in done], ["created", "failed"])
        self.assertIn("Permissions error", done[1]["note"])
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 5)), [])
        self.net.routes = OK_ROUTES
        again = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 16))
        self.assertEqual([(e["kind"], e["status"], e["attempts"]) for e in again], [("facebook", "created", 2)])
        self.assertEqual(len(self.store.history), 2)

    def test_override_and_skip(self):
        s = self.store.schedules[0]
        s["overrides"]["2027-11-14"] = {"title": "Harvest Festival ({date})", "description": ""}
        s["overrides"]["2027-11-21"] = {"skip": True}
        items = engine.upcoming(self.store, datetime(2027, 11, 13, 9, 0))
        self.assertEqual((items[0]["title"], items[0]["description"], items[0]["overridden"]),
                         ("Harvest Festival (November 14, 2027)", "", True))
        self.assertTrue(items[1]["skipped"])
        self.assertEqual((items[2]["title"], items[2]["overridden"]), ("Sunday Service - November 28, 2027", False))
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 20, 12, 0)), [])

    def test_chosen_destinations_only_and_disabled(self):
        self.store.schedules[0]["destinations"] = ["fb", "gone"]
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual([e["kind"] for e in done], ["facebook"])
        self.store.schedules[0]["enabled"] = False
        self.assertEqual(engine.upcoming(self.store, datetime(2027, 11, 15)), [])

    def test_schedule_now_respects_facebooks_week(self):
        item = engine.upcoming(self.store, datetime(2027, 11, 1, 12, 0))[1]  # Sunday the 14th, 13 days ahead
        done = engine.create_now(self.store, self.vault, item, datetime(2027, 11, 1, 12, 0))
        self.assertEqual([e["status"] for e in done], ["created", "failed"])
        self.assertIn("7 days", done[1]["note"])

    def test_missing_secret_and_revoked_sign_in(self):
        self.vault.forget("fb", "facebook")
        self.net.routes = [("oauth2.googleapis.com/token", 400, {"error": "invalid_grant",
                                                                 "error_description": "Token has been expired"})]
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertIn("Reconnect", done[0]["note"])
        self.assertIn("7 days", done[0]["note"])
        self.assertIn("missing from the keychain", done[1]["note"])

    def test_facebook_event_link_and_description_is_never_empty(self):
        self.net.routes = [("/live_videos", 200, {"id": "fb456", "event_id": "777"})] + OK_ROUTES
        self.store.schedules[0].update(destinations=["fb"], description="")
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual(done[0]["url"], "https://www.facebook.com/events/777")
        form = dict(urllib.parse.parse_qsl(self.net.calls[0]["data"].decode()))
        self.assertEqual(form["description"], "Sunday Service - November 14, 2027")

    def test_facebook_persistent_key(self):
        self.store.destination("fb")["options"] = {"persistent_key": True}
        self.store.schedules[0]["destinations"] = ["fb"]
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        call = next(c for c in self.net.calls if c["url"].endswith("/fb456") and c["method"] == "POST")
        self.assertEqual(call["data"], b"persistent_stream_key_status=ENABLE")
        self.assertEqual((done[0]["status"], done[0]["note"]), ("created", ""))

    def test_facebook_persistent_key_refused_still_creates(self):
        self.store.destination("fb")["options"] = {"persistent_key": True}
        self.store.schedules[0]["destinations"] = ["fb"]
        real = self.net

        def refuse(method, url, headers, data, timeout):
            if method == "POST" and url.endswith("/fb456"):
                return 400, b'{"error": {"message": "(#100) Invalid parameter"}}'
            return real(method, url, headers, data, timeout)
        net.send = refuse
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual(done[0]["status"], "created")
        self.assertIn("did not switch on the persistent stream key", done[0]["note"])

    def test_youtube_live_not_enabled(self):
        self.net.routes = [("liveBroadcasts", 403, {"error": {"message": "x", "errors": [
            {"reason": "liveStreamingNotEnabled"}]}})] + OK_ROUTES
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertIn("youtube.com/features", done[0]["note"])


class ChangeTest(Base):
    """One-time streams, moving one stream, updating and re-checking what was created."""

    def setUp(self):
        super().setUp()
        self.store.schedules[0]["destinations"] = ["yt"]
        self.sat = datetime(2027, 11, 13, 9, 0)

    def test_one_time_stream(self):
        once = sunday_schedule(id="s2", name="Christmas Eve", once="2027-12-24", weekdays=[], time="19:00",
                               title="Christmas Eve - {date}", destinations=["yt"])
        self.store.schedules[:] = [once]
        self.assertEqual(recurrence.describe(once),
                         "Once, on Friday, December 24, 2027 at 7:00 PM · created 1 day before at 9:00 AM")
        items = engine.upcoming(self.store, datetime(2027, 10, 1))   # shown although it is months away
        self.assertEqual([(i["when"], i["title"]) for i in items],
                         [(datetime(2027, 12, 24, 19, 0), "Christmas Eve - December 24, 2027")])
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 12, 22, 12, 0)), [])
        done = engine.run_due(self.store, self.vault, datetime(2027, 12, 23, 9, 0))
        self.assertEqual([e["status"] for e in done], ["created"])
        self.assertEqual(engine.upcoming(self.store, datetime(2027, 12, 24, 19, 1)), [])   # and then never again

    def test_one_stream_moved_to_another_time(self):
        self.store.schedules[0]["overrides"]["2027-11-14"] = {"time": "08:30"}
        item = engine.upcoming(self.store, self.sat)[0]
        self.assertEqual((item["when"], item["overridden"]), (datetime(2027, 11, 14, 8, 30), True))
        self.assertEqual(engine.upcoming(self.store, self.sat)[1]["when"], datetime(2027, 11, 21, 8, 0))
        engine.run_due(self.store, self.vault, self.sat)
        body = json.loads(next(c for c in self.net.calls if c["method"] == "POST" and "liveBroadcasts?" in c["url"])["data"])
        self.assertEqual(body["snippet"]["scheduledStartTime"],
                         recurrence.to_utc(datetime(2027, 11, 14, 8, 30)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        # still listed between the schedule's time and the moved time on the day itself
        self.assertEqual(engine.upcoming(self.store, datetime(2027, 11, 14, 8, 10))[0]["when"].minute, 30)

    def test_editing_a_stream_that_exists_changes_it_in_place(self):
        engine.run_due(self.store, self.vault, self.sat)
        self.store.schedules[0]["overrides"]["2027-11-14"] = {"time": "08:30", "title": "Moved - {date}",
                                                            "description": "New words"}
        done = engine.sync(self.store, self.vault, engine.find(self.store, "s1", "2027-11-14", self.sat), self.sat)
        put = next(c for c in self.net.calls if c["method"] == "PUT")
        self.assertEqual(json.loads(put["data"]), {"id": "yt123", "status": {"privacyStatus": "unlisted"}, "snippet": {
            "title": "Moved - November 14, 2027", "description": "New words",
            "scheduledStartTime": recurrence.to_utc(datetime(2027, 11, 14, 8, 30)).strftime("%Y-%m-%dT%H:%M:%SZ")}})
        self.assertIn("part=snippet%2Cstatus", put["url"])
        self.assertEqual(len([c for c in self.net.calls if c["method"] == "POST" and "liveBroadcasts?" in c["url"]]), 1)
        self.assertEqual((done[0]["status"], done[0]["title"], done[0]["url"], done[0]["when"]),
                         ("created", "Moved - November 14, 2027", "https://www.youtube.com/watch?v=yt123",
                          "2027-11-14T08:30"))
        self.assertEqual(len(self.store.history), 1)

    def test_update_now_creates_again_what_was_deleted(self):
        engine.run_due(self.store, self.vault, self.sat)
        self.net.routes = [("GET liveBroadcasts", 200, {"items": []}),
                           ("liveBroadcasts", 200, {"id": "yt999"})] + OK_ROUTES
        done = engine.sync(self.store, self.vault, engine.find(self.store, "s1", "2027-11-14", self.sat), self.sat)
        self.assertEqual(done[0]["url"], "https://www.youtube.com/watch?v=yt999")
        self.assertFalse(any(c["method"] == "PUT" for c in self.net.calls))

    def test_check_finds_a_deleted_stream_and_creates_it_again(self):
        engine.run_due(self.store, self.vault, self.sat)
        self.assertEqual(engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, 5)), [])   # all still there
        self.net.routes = [("GET liveBroadcasts", 200, {"items": []}),
                           ("liveBroadcasts", 200, {"id": "yt999"})] + OK_ROUTES
        done = engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, 6))
        self.assertEqual([(e["status"], e["remote_id"]) for e in done], [("created", "yt999")])
        self.assertNotIn("redo", self.store.history[0])
        self.assertEqual(len(self.store.history), 1)

    def test_check_that_cannot_reach_youtube_changes_nothing(self):
        engine.run_due(self.store, self.vault, self.sat)
        self.net.routes = [("GET liveBroadcasts", 500, {"error": {"message": "Backend error"}})] + OK_ROUTES
        self.assertEqual(engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, 6)), [])
        self.assertEqual(self.store.history[0]["status"], "created")
        self.assertIn("Could not be checked", self.store.history[0]["note"])

    def test_a_stream_scheduled_early_by_hand_is_also_put_back(self):
        early = datetime(2027, 11, 9, 12, 0)   # Tuesday: long before Saturday's create time
        engine.create_now(self.store, self.vault, engine.find(self.store, "s1", "2027-11-14", early), early)
        self.net.routes = [("GET liveBroadcasts", 200, {"items": []}),
                           ("liveBroadcasts", 200, {"id": "yt999"})] + OK_ROUTES
        done = engine.check(self.store, self.vault, datetime(2027, 11, 9, 12, 5))
        self.assertEqual([(e["status"], e["remote_id"]) for e in done], [("created", "yt999")])


class ChurchPictureTest(Base):
    def setUp(self):
        super().setUp()
        self.old_dir = os.environ.get("STREAM_SCHEDULER_DATA_DIR")
        os.environ["STREAM_SCHEDULER_DATA_DIR"] = os.path.join(self.dir.name, "data")
        self.addCleanup(self.restore_dir)
        self.advent, self.eve, self.green = (pictures.add(self.png(c)) for c in (0x112233, 0x445566, 0x778899))
        self.own, self.other = self.png(0xAA0000), self.png(0x00BB00)
        self.store.settings["church_year"] = {"tradition": "lutheran3", "thumbnails": {}}
        self.store.schedules[0]["follow_church_year"] = True
        self.store.destinations[:] = self.store.destinations[:1]
        self.store.schedules[0]["destinations"] = ["yt"]

    def restore_dir(self):
        if self.old_dir is None:
            os.environ.pop("STREAM_SCHEDULER_DATA_DIR", None)
        else:
            os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.old_dir

    def png(self, colour):
        path = os.path.join(self.dir.name, f"src{colour:x}.png")
        image = QImage(16, 9, QImage.Format_RGB32)
        image.fill(colour)
        self.assertTrue(image.save(path))
        return path

    def test_order_of_choice(self):
        s = self.store.schedules[0]; cy = self.store.settings["church_year"]
        cy["thumbnails"].update(advent=self.advent, christmas_eve=self.eve)
        s["thumbnail"] = self.own
        when = datetime(2026, 12, 13, 8)
        self.assertEqual(engine.picture_for(self.store, s, when)["why"], "Advent picture")
        s["overrides"]["2026-12-13"] = {"thumbnail": self.other}
        self.assertEqual(engine.picture_for(self.store, s, when)["path"], self.other)
        self.assertEqual(engine.picture_for(self.store, s, when)["why"], "Chosen for this stream")
        s["overrides"]["2026-12-13"] = {"church_year": False}
        self.assertEqual(engine.picture_for(self.store, s, when)["path"], self.own)
        self.assertEqual(engine.picture_for(self.store, s, when)["why"], "The schedule's own")
        eve = datetime(2026, 12, 24, 18)
        self.assertEqual(engine.picture_for(self.store, s, eve)["why"], "Christmas Eve picture")
        del cy["thumbnails"]["christmas_eve"]
        self.assertEqual(engine.picture_for(self.store, s, eve)["why"], "No Christmas picture: the schedule's own")
        s["thumbnail"] = ""
        self.assertEqual(engine.picture_for(self.store, s, eve)["why"], "No Christmas picture: YouTube's own picture")

    def test_existing_schedules_do_not_change(self):
        s = self.store.schedules[0]; s.pop("follow_church_year")
        self.store.settings["church_year"]["thumbnails"]["advent"] = self.advent
        self.assertEqual(engine.picture_for(self.store, s, datetime(2026, 12, 13, 8))["why"], "YouTube's own picture")

    def test_missing_file_falls_back(self):
        self.store.settings["church_year"]["thumbnails"]["advent"] = "0" * 64 + ".png"
        got = engine.picture_for(self.store, self.store.schedules[0], datetime(2026, 12, 13, 8))
        self.assertEqual(got["path"], "")
        self.assertTrue(got["why"].endswith("(the Advent picture is missing)"))

    def test_missing_feast_picture_covered_by_season_keeps_the_note(self):
        self.store.settings["church_year"]["thumbnails"].update(christmas=self.advent, christmas_eve="0" * 64 + ".png")
        got = engine.picture_for(self.store, self.store.schedules[0], datetime(2026, 12, 24, 18))
        self.assertEqual(got["path"], pictures.path(self.advent))
        self.assertEqual(got["why"], "Christmas picture (the Christmas Eve picture is missing)")
        self.assertFalse(got["why"].startswith("No "))

    def test_upcoming_church_day_ignores_the_follow_switch(self):
        s = self.store.schedules[0]; s["follow_church_year"] = False
        item = engine.find(self.store, "s1", "2026-12-13", now=datetime(2026, 12, 10, 9))
        self.assertEqual(item["church"]["name"], "Third Sunday in Advent")
        self.store.settings["church_year"]["tradition"] = ""
        self.assertIsNone(engine.find(self.store, "s1", "2026-12-13", now=datetime(2026, 12, 10, 9))["church"])

    def test_time_change_crosses_the_evening_line(self):
        s = self.store.schedules[0]; s["weekdays"] = [5]          # Saturdays
        s["overrides"]["2026-11-28"] = {"time": "17:00"}
        self.store.settings["church_year"]["thumbnails"].update(advent=self.advent, pentecost=self.green)
        item = engine.find(self.store, "s1", "2026-11-28", now=datetime(2026, 11, 20, 9))
        self.assertEqual(item["church"]["season"], "advent")
        self.assertEqual(item["thumbnail"], pictures.path(self.advent))
        self.assertEqual(engine.preview(self.store, s, 1, datetime(2026, 11, 27, 9))[0]["picture"],
                         pictures.path(self.advent))

    def test_preview_title_uses_the_moved_time(self):
        s = self.store.schedules[0]; s["weekdays"] = [5]
        s["title"] = "Service {season}"
        s["overrides"]["2026-11-28"] = {"time": "17:00"}   # Saturday evening: Advent 1 after the move
        stream = engine.preview(self.store, s, 1, datetime(2026, 11, 27, 9))[0]
        self.assertEqual(stream["title"], "Service Advent")
        self.assertEqual(engine.find(self.store, "s1", "2026-11-28", now=datetime(2026, 11, 20, 9))["title"],
                         stream["title"])

    def test_created_entry_records_why_and_whether_youtube_took_the_picture(self):
        self.store.settings["church_year"]["thumbnails"]["advent"] = self.advent
        engine.run_due(self.store, self.vault, datetime(2026, 12, 12, 10))
        entry = self.store.entry("s1", "2026-12-13", "yt")
        self.assertEqual((entry["picture_why"], entry["picture_ok"]), ("Advent picture", True))

    def test_a_refused_picture_is_recorded_and_the_stream_is_still_created(self):
        self.store.settings["church_year"]["thumbnails"]["advent"] = self.advent
        self.net.routes = [("thumbnails/set", 403, {"error": {"message": "no"}})] + OK_ROUTES
        engine.run_due(self.store, self.vault, datetime(2026, 12, 12, 10))
        entry = self.store.entry("s1", "2026-12-13", "yt")
        self.assertEqual(entry["status"], "created")
        self.assertIs(entry["picture_ok"], False)
        self.assertEqual(entry["picture_why"], "Advent picture")
        self.assertTrue(entry["picture_note"].startswith("The thumbnail could not be set"))
        self.assertNotIn("playlist", entry["picture_note"])

    def test_no_picture_is_recorded_as_none(self):
        engine.run_due(self.store, self.vault, datetime(2026, 12, 12, 10))
        entry = self.store.entry("s1", "2026-12-13", "yt")
        self.assertIsNone(entry["picture_ok"])
        self.assertEqual(entry["picture_why"], "No Advent picture: YouTube's own picture")

    def test_a_resend_updates_the_recorded_outcome(self):
        cy = self.store.settings["church_year"]["thumbnails"]
        cy["advent"] = self.advent
        now = datetime(2026, 12, 12, 10)
        self.net.routes = [("thumbnails/set", 403, {"error": {"message": "no"}})] + OK_ROUTES
        engine.run_due(self.store, self.vault, now)
        self.net.routes = OK_ROUTES
        cy["advent"] = self.green
        engine.run_due(self.store, self.vault, now + timedelta(minutes=5))
        entry = self.store.entry("s1", "2026-12-13", "yt")
        self.assertIs(entry["picture_ok"], True)
        self.assertEqual(entry["picture"], self.green)

    def test_picture_file_round_trips_a_name_and_a_path(self):
        self.assertEqual(engine.picture_file(engine.picture_id(pictures.path(self.advent))), pictures.path(self.advent))
        self.assertEqual(engine.picture_file(self.own), self.own)
        self.assertEqual(engine.picture_file(""), "")

    def test_changed_picture_is_sent_again_old_entries_left_alone(self):
        cy = self.store.settings["church_year"]["thumbnails"]
        cy["advent"] = self.advent
        now = datetime(2026, 12, 12, 10)   # the day before Advent 3 (Dec 13)
        engine.run_due(self.store, self.vault, now)
        entry = self.store.entry("s1", "2026-12-13", "yt")
        self.assertEqual(entry["status"], "created")
        self.assertEqual(entry["picture"], self.advent)
        sets = lambda: [c for c in self.net.calls if "thumbnails/set" in c["url"]]
        before = len(sets())
        engine.run_due(self.store, self.vault, now)
        self.assertEqual(len(sets()), before)       # nothing changed: nothing sent
        cy["advent"] = self.green
        done = engine.run_due(self.store, self.vault, now)
        self.assertEqual(len(sets()), before + 1)
        self.assertEqual(done, [])                  # no "Stream scheduled" alert for it
        self.assertEqual(self.store.entry("s1", "2026-12-13", "yt")["picture"], self.green)
        engine.run_due(self.store, self.vault, now)
        self.assertEqual(len(sets()), before + 1)
        cy["advent"] = self.advent                  # an entry made before this feature
        del self.store.entry("s1", "2026-12-13", "yt")["picture"]
        engine.run_due(self.store, self.vault, now)
        self.assertEqual(len(sets()), before + 1)

    def test_failed_resend_keeps_the_old_picture_to_retry(self):
        cy = self.store.settings["church_year"]["thumbnails"]
        cy["advent"] = self.advent
        now = datetime(2026, 12, 12, 10)
        engine.run_due(self.store, self.vault, now)
        cy["advent"] = self.green
        self.net.routes = [("thumbnails/set", 500, {"error": {"message": "nope"}})] + OK_ROUTES
        sets = lambda: [c for c in self.net.calls if "thumbnails/set" in c["url"]]
        before = len(sets())
        engine.run_due(self.store, self.vault, now)
        self.assertEqual(len(sets()), before + 1)
        entry = self.store.entry("s1", "2026-12-13", "yt")
        self.assertEqual(entry["picture"], self.advent)
        self.assertIn("thumbnail could not be set", entry["note"])
        self.net.routes = OK_ROUTES
        engine.run_due(self.store, self.vault, now + timedelta(minutes=5))
        self.assertEqual(len(sets()), before + 1)     # waits RETRY_AFTER
        engine.run_due(self.store, self.vault, now + timedelta(minutes=16))
        self.assertNotIn("picture_tried", self.store.entry("s1", "2026-12-13", "yt"))
        self.assertEqual(self.store.entry("s1", "2026-12-13", "yt")["picture"], self.green)
        self.assertEqual(self.store.entry("s1", "2026-12-13", "yt")["note"], "")   # the failed try's note is gone

    def _resend_after(self, status, later):
        cy = self.store.settings["church_year"]["thumbnails"]
        cy["advent"] = self.advent
        self.store.schedules[0]["overrides"]["2026-12-13"] = {"time": "20:00"}   # still ahead a day later
        now = datetime(2026, 12, 12, 10)
        engine.run_due(self.store, self.vault, now)
        cy["advent"] = self.green
        self.net.routes = [("thumbnails/set", status, {"error": {"message": "nope"}})] + OK_ROUTES
        sets = lambda: len([c for c in self.net.calls if "thumbnails/set" in c["url"]])
        engine.run_due(self.store, self.vault, now)
        first = sets()
        engine.run_due(self.store, self.vault, now + later)
        return sets() - first

    def test_a_refused_resend_is_not_retried_after_a_quarter_hour(self):
        self.assertEqual(self._resend_after(403, timedelta(minutes=16)), 0)

    def test_a_refused_resend_is_retried_after_a_day(self):
        self.assertEqual(self._resend_after(403, timedelta(hours=24, minutes=1)), 1)

    def test_another_failed_resend_is_retried_after_a_quarter_hour(self):
        self.assertEqual(self._resend_after(500, timedelta(minutes=16)), 1)

    def test_the_same_picture_in_another_data_folder_is_not_sent_again(self):
        cy = self.store.settings["church_year"]["thumbnails"]
        cy["advent"] = self.advent
        now = datetime(2026, 12, 12, 10)
        engine.run_due(self.store, self.vault, now)
        entry = self.store.entry("s1", "2026-12-13", "yt")
        sets = lambda: len([c for c in self.net.calls if "thumbnails/set" in c["url"]])
        before = sets()
        other = os.path.join(self.dir.name, "elsewhere")
        os.makedirs(os.path.join(other, "pictures"))
        shutil.copy(pictures.path(self.advent), os.path.join(other, "pictures", self.advent))
        old = os.environ["STREAM_SCHEDULER_DATA_DIR"]
        os.environ["STREAM_SCHEDULER_DATA_DIR"] = other
        self.addCleanup(os.environ.__setitem__, "STREAM_SCHEDULER_DATA_DIR", old)
        engine.run_due(self.store, self.vault, now)
        self.assertEqual(sets(), before)
        entry["picture"] = os.path.join(old, "pictures", self.advent)   # an entry from before: the old full path
        engine.run_due(self.store, self.vault, now)
        self.assertEqual(sets(), before)


class BannerTest(Base):
    ROUTES = [
        ("channelBanners/insert", 200, {"url": "https://yt/b1"}),
        ("GET channels", 200, {"items": [{"id": "UC1", "brandingSettings": {
            "channel": {"description": "Our church", "keywords": "faith"},
            "image": {"bannerExternalUrl": "https://yt/orig"}}}]}),
        ("PUT channels", 200, {}),
    ]

    def setUp(self):
        super().setUp()
        self.old_dir = os.environ.get("STREAM_SCHEDULER_DATA_DIR")
        os.environ["STREAM_SCHEDULER_DATA_DIR"] = os.path.join(self.dir.name, "data")
        self.addCleanup(self.restore_dir)
        self.net.routes = self.ROUTES + list(OK_ROUTES)
        self.advent, self.everyday = (pictures.add(self.png(c)) for c in (0x112233, 0x445566))
        self.store.settings["church_year"] = {
            "tradition": "lutheran3", "thumbnails": {}, "banners": {"advent": self.advent},
            "banner_everyday": self.everyday, "banner_channels": ["yt"]}

    def restore_dir(self):
        if self.old_dir is None:
            os.environ.pop("STREAM_SCHEDULER_DATA_DIR", None)
        else:
            os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.old_dir

    def png(self, colour):
        path = os.path.join(self.dir.name, f"banner{colour:x}.png")
        image = QImage(2560, 1440, QImage.Format_RGB32)
        image.fill(colour)
        self.assertTrue(image.save(path))
        return path

    def calls(self, method, part):
        return [c for c in self.net.calls if c["method"] == method and part in c["url"]]

    def test_sets_once_per_season_and_keeps_branding(self):
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual([e["status"] for e in made], ["created"])
        self.assertEqual(made[0]["kind"], "banner")
        self.assertEqual(made[0]["schedule_id"], "")
        self.assertTrue(made[0]["id"])
        put = self.calls("PUT", "/channels")[0]
        sent = json.loads(put["data"])["brandingSettings"]
        self.assertEqual(sent["channel"], {"description": "Our church", "keywords": "faith"})
        self.assertEqual(sent["image"]["bannerExternalUrl"], "https://yt/b1")
        self.assertEqual(json.loads(put["data"])["id"], "UC1")
        self.assertEqual(self.store.destination("yt")["banner_original"], "https://yt/orig")
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 12, 6, 9)), [])
        self.assertEqual(len(self.calls("POST", "channelBanners/insert")), 1)

    def test_everyday_then_leave_alone(self):
        made = engine.banner_due(self.store, self.vault, datetime(2026, 12, 25, 9))   # Christmas: no banner of its own
        self.assertEqual([e["status"] for e in made], ["created"])
        self.assertEqual(len(self.calls("POST", "channelBanners/insert")), 1)
        self.net.calls.clear()
        self.store.destination("yt").pop("banner_last")
        self.store.settings["church_year"]["banner_everyday"] = ""
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 12, 25, 9)), [])
        self.assertEqual(self.net.calls, [])

    def test_turning_off_puts_the_original_back_without_upload(self):
        for how in ("channels", "tradition"):
            with self.subTest(how):
                dest = self.store.destination("yt")
                for key in ("banner_last", "banner_original", "banner_tried"):
                    dest.pop(key, None)
                cy = self.store.settings["church_year"]
                cy.update(tradition="lutheran3", banner_channels=["yt"])
                engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
                self.net.calls.clear()
                if how == "channels":
                    cy["banner_channels"] = []
                else:
                    cy["tradition"] = ""
                made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 10))
                self.assertEqual([(e["status"], e["title"]) for e in made], [("created", "Original banner put back")])
                self.assertEqual(self.calls("POST", "channelBanners/insert"), [])
                puts = self.calls("PUT", "/channels")
                self.assertEqual(len(puts), 1)
                self.assertEqual(json.loads(puts[0]["data"])["brandingSettings"]["image"]["bannerExternalUrl"],
                                 "https://yt/orig")
                self.assertNotIn("banner_last", dest)
                self.assertNotIn("banner_original", dest)
                self.net.calls.clear()
                self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 20)), [])
                self.assertEqual(self.net.calls, [])

    def test_off_when_the_channel_had_no_banner(self):
        self.net.routes[:0] = [("GET channels", 200, {"items": [{"id": "UC1", "brandingSettings": {}}]})]
        engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual(self.store.destination("yt")["banner_original"], "")
        self.net.calls.clear()
        self.store.settings["church_year"]["banner_channels"] = []
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 10))
        self.assertEqual(made[0]["status"], "created")
        self.assertIn("YouTube cannot remove one", made[0]["note"])
        self.assertEqual(self.net.calls, [])
        self.assertNotIn("banner_last", self.store.destination("yt"))

    def test_refused_is_reported_and_retried_later(self):
        self.net.routes[:0] = [("channelBanners/insert", 403, {"error": {
            "message": "The channel is not verified.", "errors": [{"reason": "forbidden"}]}})]
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual(made[0]["status"], "failed")
        self.assertIn("not verified", made[0]["note"])
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 10)), [])   # waits
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 25)), [])
        self.assertEqual(len(engine.banner_due(self.store, self.vault, datetime(2026, 11, 30, 0, 6))), 1)

    def test_outside_every_season_the_everyday_banner_is_used(self):
        self.store.settings["church_year"]["tradition"] = "none"
        made = engine.banner_due(self.store, self.vault, datetime(2027, 2, 15, 9))
        self.assertEqual([e["status"] for e in made], ["created"])
        self.assertEqual(len(self.calls("POST", "channelBanners/insert")), 1)
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2027, 2, 16, 9)), [])   # once
        self.store.settings["church_year"]["banner_everyday"] = ""
        self.store.destination("yt").pop("banner_last")
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2027, 2, 17, 9)), [])   # nothing to put

    def test_a_channel_whose_branding_has_a_null_image(self):
        self.net.routes = [("GET channels", 200, {"items": [{"id": "UC1", "brandingSettings": {"image": None}}]})] \
            + self.net.routes
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual([e["status"] for e in made], ["created"])
        self.assertEqual(self.store.destination("yt")["banner_original"], "")

    def test_a_refusal_waits_a_day_but_other_errors_a_quarter_hour(self):
        self.net.routes = [("channelBanners/insert", 403, {"error": {"message": "No."}})] + self.net.routes
        engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual(engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 21)), [])
        self.assertEqual(len(engine.banner_due(self.store, self.vault, datetime(2026, 11, 30, 0, 6))), 1)

    def test_a_retry_does_not_send_the_picture_again(self):
        self.net.routes = [("PUT channels", 500, {})] + self.net.routes
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual(made[0]["status"], "failed")
        self.net.routes.pop(0)
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 21))
        self.assertEqual([e["status"] for e in made], ["created"])
        self.assertEqual(len(self.calls("POST", "channelBanners/insert")), 1)
        self.assertEqual(json.loads(self.calls("PUT", "/channels")[-1]["data"])["brandingSettings"]["image"]
                         ["bannerExternalUrl"], "https://yt/b1")
        self.assertNotIn("banner_uploaded", self.store.destination("yt"))

    def test_missing_picture_counts_as_empty(self):
        os.remove(pictures.path(self.advent))
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertEqual(len(made), 1)   # the everyday one is used instead
        self.assertEqual(len(self.calls("POST", "channelBanners/insert")), 1)

    def test_success_clears_the_retry_wait(self):
        self.net.routes[:0] = [("channelBanners/insert", 500, {})]
        engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        self.assertIn("banner_tried", self.store.destination("yt"))
        self.net.routes.pop(0)
        engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 30))
        self.assertNotIn("banner_tried", self.store.destination("yt"))

    def test_banner_entries_are_reported_in_their_own_words(self):
        import notify
        sent = []
        real = notify.send
        notify.send = lambda store, vault, title, text, url="", urgent=False: sent.append((title, text)) or True
        self.addCleanup(setattr, notify, "send", real)
        notify.settings(self.store)["channels"]["discord"] = {"on": True}
        self.net.routes[:0] = [("channelBanners/insert", 403, {"error": {"message": "Not verified."}})]
        made = engine.banner_due(self.store, self.vault, datetime(2026, 11, 29, 0, 5))
        notify.report_entries(self.store, self.vault, made)
        notify.report_entries(self.store, self.vault, made)
        self.assertEqual([t for t, _ in sent], ["The channel banner could not be changed"])
        self.assertIn("Not verified.", sent[0][1])
        self.assertNotIn("15 minutes", sent[0][1])
        self.assertIn("tries again later", sent[0][1])
        self.assertIn("Our channel", sent[0][1])
        again = engine.banner_due(self.store, self.vault, datetime(2026, 11, 30, 0, 30))   # tried again, same refusal
        self.assertEqual(again[0]["attempts"], 2)
        notify.report_entries(self.store, self.vault, again)
        self.assertEqual(len(sent), 1)


class WixTest(Base):
    def setUp(self):
        super().setUp()
        self.store.destinations.append(
            {"id": "wx", "kind": "wix", "name": "Website", "account_id": "SITE-1",
             "options": {"collection": "Livestream", "item_id": "item-9", "url_field": "videoUrl",
                         "title_field": "title", "publish": False, "page_url": "https://example.org/live"}})
        self.vault.set("wx", "api_key", "SECRET-WIX")
        self.store.schedules[0]["destinations"] = ["wx", "yt"]   # the website is listed first on purpose
        self.net.routes = [
            ("site-publisher", 200, {}),
            ("wix-data/v2/items/item-9", 200, {"dataItem": {"id": "item-9", "data": {
                "_id": "item-9", "title": "Old", "videoUrl": "https://old", "notes": "keep me"}}})] + OK_ROUTES

    def test_the_website_gets_the_youtube_link_after_youtube(self):
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual([(e["kind"], e["status"]) for e in done], [("youtube", "created"), ("wix", "created")])
        self.assertEqual(done[1]["url"], "https://example.org/live")
        put = next(c for c in self.net.calls if c["method"] == "PUT")
        self.assertEqual((put["headers"]["Authorization"], put["headers"]["wix-site-id"]), ("SECRET-WIX", "SITE-1"))
        self.assertEqual(json.loads(put["data"]), {"dataCollectionId": "Livestream", "dataItem": {
            "id": "item-9", "data": {"_id": "item-9", "title": "Sunday Service - November 14, 2027",
                                     "videoUrl": "https://www.youtube.com/watch?v=yt123", "notes": "keep me"}}})
        self.assertFalse(any("site-publisher" in c["url"] for c in self.net.calls))
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 30)), [])

    def test_waits_when_youtube_failed_and_follows_when_it_works(self):
        ok = self.net.routes
        self.net.routes = [("liveBroadcasts", 500, {"error": {"message": "Backend error"}})] + ok
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual([(e["kind"], e["status"]) for e in done], [("youtube", "failed"), ("wix", "failed")])
        self.assertIn("Waiting for this schedule's YouTube stream", done[1]["note"])
        self.assertFalse(any(c["method"] == "PUT" for c in self.net.calls))
        self.net.routes = ok
        again = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 20))
        self.assertEqual([(e["kind"], e["status"]) for e in again], [("youtube", "created"), ("wix", "created")])

    def test_publish_when_asked_and_a_refused_publish_is_only_a_note(self):
        self.store.destination("wx")["options"]["publish"] = True
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertTrue(any("site-publisher/v1/site/publish" in c["url"] for c in self.net.calls))
        self.assertEqual((done[1]["status"], done[1]["note"]), ("created", ""))
        self.store.history.clear()
        self.net.routes = [("site-publisher", 403, {"message": "Permission denied"})] + self.net.routes
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual(done[1]["status"], "created")
        self.assertIn("did not publish the site", done[1]["note"])

    def test_title_field_is_optional_and_a_bad_key_is_explained(self):
        self.store.destination("wx")["options"]["title_field"] = ""
        engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        put = next(c for c in self.net.calls if c["method"] == "PUT")
        self.assertEqual(json.loads(put["data"])["dataItem"]["data"]["title"], "Old")
        self.store.history.clear()
        self.net.routes = [("wix-data", 403, {"message": "Forbidden"})] + self.net.routes
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertIn("Wix refused the API key", done[1]["note"])
        self.assertNotIn("SECRET", done[1]["note"])

    def test_the_website_follows_a_stream_that_was_created_again(self):
        sat = datetime(2027, 11, 13, 9, 0)
        engine.run_due(self.store, self.vault, sat)
        shown = {"dataItem": {"id": "item-9", "data": {"_id": "item-9", "videoUrl": "https://www.youtube.com/watch?v=yt123"}}}
        self.net.routes = [("GET wix-data/v2/items/item-9", 200, shown)] + self.net.routes
        self.assertEqual(engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, 5)), [])   # both still right
        self.net.routes = [("GET liveBroadcasts", 200, {"items": []}),
                           ("liveBroadcasts", 200, {"id": "yt999"})] + self.net.routes
        self.net.calls.clear()
        done = engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, 6))
        self.assertEqual([(e["kind"], e["status"]) for e in done], [("youtube", "created"), ("wix", "created")])
        put = next(c for c in self.net.calls if c["method"] == "PUT")
        self.assertEqual(json.loads(put["data"])["dataItem"]["data"]["videoUrl"], "https://www.youtube.com/watch?v=yt999")

    def test_check_puts_back_a_link_someone_changed_on_the_website(self):
        engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))   # the fake site still answers "https://old"
        self.net.calls.clear()
        done = engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, 5))
        self.assertEqual([(e["kind"], e["status"]) for e in done], [("wix", "created")])
        self.assertTrue(any(c["method"] == "PUT" and "wix-data" in c["url"] for c in self.net.calls))

    def test_facebook_is_skipped_while_it_is_switched_off(self):
        engine.ENABLED = {"youtube", "wix"}
        self.store.schedules[0]["destinations"] = ["fb", "yt"]
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 0))
        self.assertEqual([e["kind"] for e in done], ["youtube"])

    def test_items_list(self):
        import wix
        self.net.routes = [("items/query", 200, {"dataItems": [{"id": "a", "data": {"_id": "a", "title": "Sunday"}}]})]
        self.assertEqual(wix.items("k", "s", "Livestream"), [{"id": "a", "data": {"_id": "a", "title": "Sunday"}}])
        self.assertEqual(json.loads(self.net.calls[0]["data"])["dataCollectionId"], "Livestream")


class PlatformTest(Base):
    def test_facebook_pages_keeps_the_exchange_out_of_sight(self):
        self.net.routes = [
            ("oauth/access_token", 200, {"access_token": "LONG"}),
            ("me/accounts", 200, {"data": [{"id": "1", "name": "A", "access_token": "PA"}, {"id": "2", "name": "B"}]})]
        self.assertEqual(facebook.pages("app", "sec", " short "), [{"id": "1", "name": "A", "token": "PA"}])
        self.assertIn("fb_exchange_token=short", self.net.calls[0]["url"])
        self.assertEqual(self.net.calls[1]["headers"]["Authorization"], "Bearer LONG")

    def test_youtube_streams_and_channel(self):
        self.net.routes = [
            ("liveStreams", 200, {"items": [{"id": "a", "snippet": {"title": "Default"},
                                             "contentDetails": {"isReusable": True}},
                                            {"id": "b", "snippet": {"title": "Once"},
                                             "contentDetails": {"isReusable": False}}]}),
            ("channels", 200, {"items": []})]
        self.assertEqual(youtube.streams("t"), [{"id": "a", "title": "Default"}])
        with self.assertRaises(net.ApiError):
            youtube.channel("t")

    def test_sign_in_round_trip(self):
        self.net.routes = [("oauth2.googleapis.com/token", 200, {"access_token": "A", "refresh_token": "R"})]
        signin = youtube.SignIn("cid", "csecret")
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(signin.start()).query))
        self.assertEqual((query["code_challenge_method"], query["access_type"]), ("S256", "offline"))
        self.assertTrue(query["redirect_uri"].startswith("http://127.0.0.1:"))
        result = {}
        thread = threading.Thread(target=lambda: result.update(signin.wait(10)))
        thread.start()
        with self.assertRaises(Exception):  # a wrong state is not an answer... it is refused below
            urllib.request.urlopen(query["redirect_uri"] + "/favicon.ico", timeout=5)
        urllib.request.urlopen(f"{query['redirect_uri']}/?state={query['state']}&code=THECODE", timeout=5).read()
        thread.join(10)
        self.assertEqual(result["refresh_token"], "R")
        form = dict(urllib.parse.parse_qsl(self.net.calls[0]["data"].decode()))
        self.assertEqual((form["code"], form["code_verifier"]), ("THECODE", signin.verifier))

    def test_sign_in_refuses_a_forged_state(self):
        signin = youtube.SignIn("cid", "csecret")
        redirect = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(signin.start()).query))["redirect_uri"]
        errors = []

        def wait():
            try:
                signin.wait(10)
            except net.ApiError as exc:
                errors.append(str(exc))
        thread = threading.Thread(target=wait)
        thread.start()
        urllib.request.urlopen(f"{redirect}/?state=forged&code=EVIL", timeout=5).read()
        thread.join(10)
        self.assertEqual(len(errors), 1)
        self.assertEqual(self.net.calls, [])  # the forged code was never sent to Google


class VaultTest(unittest.TestCase):
    def test_refuses_a_plain_text_or_missing_keychain(self):
        import keyring
        from keyring.backends import fail
        old = keyring.get_keyring()
        self.addCleanup(keyring.set_keyring, old)
        keyring.set_keyring(fail.Keyring())
        self.assertTrue(Vault().available())
        with self.assertRaises(VaultError):
            Vault().set("d", "page_token", "x")


if __name__ == "__main__":
    unittest.main()
