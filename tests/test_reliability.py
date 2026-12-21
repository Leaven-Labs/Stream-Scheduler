"""What must hold on a bad day: no second stream after a failed change, the website on the right stream, a
damaged settings file, changes made while the app works, and the log."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import applog
import engine
import mainwindow
import net
import notify
import recurrence
import test_core as core
import ui
from store import Store
from vault import MemoryVault

SAT = datetime(2027, 11, 13, 9, 0)
OFFLINE = ("oauth2.googleapis.com/token", 500, {"error": "backend", "error_description": "Backend error"})


class FailedChangeTest(core.Base):
    """A change that YouTube did not take must never lead to a second stream."""

    def setUp(self):
        super().setUp()
        self.store.schedules[0]["destinations"] = ["yt"]
        engine.run_due(self.store, self.vault, SAT)
        self.routes = self.net.routes
        self.net.routes = [OFFLINE] + self.routes
        self.item = engine.find(self.store, "s1", "2027-11-14", SAT)
        self.failed = engine.sync(self.store, self.vault, self.item, SAT)[0]

    def created(self):
        return [c for c in self.net.calls if c["method"] == "POST" and "liveBroadcasts?" in c["url"]]

    def test_the_stream_is_still_known(self):
        self.assertEqual((self.failed["status"], self.failed["remote_id"], self.failed["url"]),
                         ("created", "yt123", "https://www.youtube.com/watch?v=yt123"))
        self.assertTrue(self.failed["unsent"])
        self.assertIn("Backend error", self.failed["note"])

    def test_the_change_is_sent_again_later_to_the_same_stream(self):
        self.net.routes = self.routes
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 5)), [])
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 16))
        self.assertEqual([(e["status"], e["remote_id"]) for e in done], [("created", "yt123")])
        self.assertNotIn("unsent", done[0])
        self.assertEqual(len(self.created()), 1)
        self.assertTrue(any(c["method"] == "PUT" for c in self.net.calls))
        self.assertEqual(engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 40)), [])

    def test_a_stream_youtube_no_longer_has_is_created_again(self):
        self.net.routes = [("GET liveBroadcasts", 200, {"items": []}),
                           ("liveBroadcasts", 200, {"id": "yt999"})] + self.routes
        done = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 16))
        self.assertEqual([(e["status"], e["remote_id"]) for e in done], [("created", "yt999")])

    def test_it_is_told_once_and_the_retry_is_not_told_as_a_new_stream(self):
        cfg = notify.settings(self.store)
        cfg["events"].update(failed=True, created=True)
        with mock.patch.object(notify, "active", return_value=["x"]), \
                mock.patch.object(notify, "send", return_value=True) as send:
            notify.report_entries(self.store, self.vault, [self.failed])
            again = engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 16))
            notify.report_entries(self.store, self.vault, again)
            self.net.routes = self.routes
            notify.report_entries(self.store, self.vault,
                                  engine.run_due(self.store, self.vault, datetime(2027, 11, 13, 9, 32)))
        self.assertEqual([c.args[2] for c in send.call_args_list], ["A change could not be sent to YouTube"])


class SiteTurnTest(core.Base):
    """One place on a website, several streams made ahead: it shows the next one."""

    def setUp(self):
        super().setUp()
        self.site = {"_id": "item-9", "videoUrl": ""}
        self.made = 0
        self.youtube_down = False
        self.store.destinations.append({"id": "wx", "kind": "wix", "name": "Website", "account_id": "S", "options": {
            "collection": "L", "item_id": "item-9", "url_field": "videoUrl"}})
        self.vault.set("wx", "api_key", "k")
        early = core.sunday_schedule(destinations=["yt", "wx"])
        late = core.sunday_schedule(id="s2", name="Late", time="10:30", destinations=["yt", "wx"])
        self.store.schedules[:] = [early, late]
        old = net.send
        self.addCleanup(setattr, net, "send", old)
        net.send = self.answer

    def answer(self, method, url, headers, data, timeout):
        if "wix-data" in url:
            if method == "PUT":
                self.site = json.loads(data)["dataItem"]["data"]
            return 200, json.dumps({"dataItem": {"data": self.site}}).encode()
        if self.youtube_down and "liveBroadcasts" in url:
            return 500, b"{}"
        if method == "POST" and "liveBroadcasts?" in url:
            self.made += 1
            return 200, json.dumps({"id": f"v{self.made}"}).encode()
        return 200, json.dumps({"access_token": "t", "id": "x", "items": [{"id": "x"}]}).encode()

    def shows(self):
        return self.site["videoUrl"].rpartition("=")[2]

    def wix(self, schedule):
        return self.store.entry(schedule, "2027-11-14", "wx")

    def at(self, hour, minute=0, day=14):
        engine.run_due(self.store, self.vault, datetime(2027, 11, day, hour, minute))
        return self.shows()

    def test_the_next_stream_is_shown_and_the_later_one_waits(self):
        engine.run_due(self.store, self.vault, SAT)
        self.assertEqual((self.made, self.shows()), (2, "v1"))
        self.assertEqual((self.wix("s1")["status"], self.wix("s2")["waiting"]), ("created", True))

    def test_check_now_does_not_change_it(self):
        engine.run_due(self.store, self.vault, SAT)
        for minute in (1, 2, 3):
            self.assertEqual(engine.check(self.store, self.vault, datetime(2027, 11, 13, 9, minute)), [])
            self.assertEqual(self.shows(), "v1")

    def test_the_site_changes_two_hours_after_the_start(self):
        engine.run_due(self.store, self.vault, SAT)
        self.assertEqual((self.at(8, 30), self.at(9, 59), self.at(10, 0)), ("v1", "v1", "v2"))
        self.assertEqual(self.wix("s2")["status"], "created")

    def test_the_site_changes_in_time_for_a_next_stream_that_is_near(self):
        self.store.schedules[1]["time"] = "09:30"
        engine.run_due(self.store, self.vault, SAT)
        self.assertEqual((self.at(9, 14), self.at(9, 15)), ("v1", "v2"))

    def test_a_stream_is_never_replaced_before_it_starts(self):
        self.store.schedules[1]["time"] = "08:10"
        engine.run_due(self.store, self.vault, SAT)
        self.assertEqual((self.at(7, 59), self.at(8, 0)), ("v1", "v2"))

    def test_an_earlier_stream_made_afterwards_takes_the_site_and_gives_it_back(self):
        self.store.schedules[0]["create_time"] = "12:00"
        self.assertEqual(self.at(9, day=13), "v1")      # only the late service exists
        self.assertEqual(self.at(12, day=13), "v2")     # now the early one does
        self.assertTrue(self.wix("s2")["waiting"])
        self.assertEqual(self.at(10), "v1")

    def test_cancelling_the_first_lets_the_next_one_show(self):
        engine.run_due(self.store, self.vault, SAT)
        engine.cancel(self.store, self.vault, engine.find(self.store, "s1", "2027-11-14", SAT), SAT)
        self.assertEqual(self.at(9, 1, day=13), "v2")

    def test_check_leaves_the_site_alone_when_youtube_does_not_answer(self):
        engine.run_due(self.store, self.vault, SAT)
        self.youtube_down = True
        self.assertEqual(engine.verify(self.store, self.vault, SAT), 0)

    def test_a_webhook_is_told_of_every_stream_at_once(self):
        self.store.destination("wx").update(kind="webhook")
        self.vault.set("wx", "url", "https://hook.example/x")
        engine.run_due(self.store, self.vault, SAT)
        self.assertEqual([self.wix(s)["status"] for s in ("s1", "s2")], ["created", "created"])


class PreviewTimeTest(core.Base):
    def test_the_start_youtube_is_told_is_the_moved_one(self):
        self.store.schedules[0].update(destinations=["yt"], overrides={"2027-11-14": {"time": "10:30"}})
        lines = dict(engine.preview(self.store, self.store.schedules[0], 1, SAT)[0]["destinations"][0]["lines"])
        self.assertEqual(lines["Starts (UTC, as YouTube is told)"],
                         recurrence.to_utc(datetime(2027, 11, 14, 10, 30)).strftime("%Y-%m-%d %H:%M"))


class DamagedFileTest(core.Base):
    def damage(self, text=""):
        with open(self.store.path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_the_last_good_copy_is_used(self):
        self.store.save()
        for text in ("", '{"schedules": [', "[]", "\0\0\0"):
            self.damage(text)
            again = Store(self.store.path)
            self.assertEqual([s["id"] for s in again.schedules], ["s1"], text)
            self.assertEqual(again.recovered, "copy")

    def test_the_damaged_file_is_kept_and_the_next_start_is_normal(self):
        self.store.save()
        self.damage("broken")
        Store(self.store.path)
        kept = [n for n in os.listdir(self.dir.name) if "damaged" in n]
        self.assertEqual(len(kept), 1)
        self.assertEqual(Store(self.store.path).recovered, "")

    def test_without_a_good_copy_it_starts_empty_and_says_so(self):
        self.damage("broken")
        again = Store(self.store.path)
        self.assertEqual((again.schedules, again.recovered), ([], "empty"))
        self.assertIn("damaged", again.recovery_text())

    def test_a_first_start_is_not_a_recovery(self):
        self.assertEqual(Store(os.path.join(self.dir.name, "new.json")).recovered, "")


class WorkQueueTest(core.Base):
    def setUp(self):
        super().setUp()
        self.app = ui.start_app([], "light")
        self.window = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
        self.addCleanup(self.window.deleteLater)
        self.started = []
        patch = mock.patch.object(ui, "run_async", lambda fn, done: self.started.append((fn, done)))
        patch.start()
        self.addCleanup(patch.stop)

    def finish(self):
        fn, done = self.started.pop(0)
        done(fn(), None)

    def test_what_the_user_asks_for_while_the_app_works_is_done_next(self):
        said = []
        self.window.work(lambda: said.append("check") or [])
        self.window.work(lambda: said.append("edit") or [])
        self.finish()
        self.assertTrue(self.window.busy)
        self.finish()
        self.assertEqual((said, self.window.busy), (["check", "edit"], False))

    def test_the_minute_check_does_not_pile_up(self):
        self.window.work(lambda: [])
        self.window.check()
        self.window.check_all()
        self.finish()
        self.assertEqual((self.started, self.window.busy), ([], False))

    def test_an_edit_reaches_a_stream_that_was_created_while_the_window_was_open(self):
        self.store.schedules[0].update(weekdays=list(range(7)), destinations=["yt"])
        item = engine.upcoming(self.store)[2]
        self.window.busy = True      # the minute's check is creating this stream right now

        class Dialog:
            exists, result = False, {"title": "New words"}

            def __init__(self, *_):
                pass

            def exec(self):
                return True
        with mock.patch.object(mainwindow, "OverrideDialog", Dialog), \
                mock.patch.object(engine, "sync", return_value=[]) as sync:
            self.window.pages[0].edit(item)
            engine.create(self.store, self.vault, item, self.store.destination("yt"))
            self.window.worked([], None)
            self.finish()
        self.assertEqual(sync.call_args.args[2]["title"], "New words")


class LogTest(core.Base):
    def setUp(self):
        super().setUp()
        self.path = applog.start(self.dir.name)
        self.addCleanup(applog.stop)

    def text(self):
        with open(self.path, encoding="utf-8") as fh:
            return fh.read()

    def test_the_outcome_of_a_stream_is_written_without_its_title(self):
        self.store.schedules[0]["destinations"] = ["yt"]
        self.net.routes = [OFFLINE] + self.net.routes
        engine.run_due(self.store, self.vault, SAT)
        self.assertIn("youtube failed 2027-11-14", self.text())
        self.assertIn("Backend error", self.text())
        self.assertNotIn("Sunday Service", self.text())

    def test_secrets_and_personal_places_are_taken_out(self):
        for secret, line in {
                "hook-key": "failed for https://discord.com/api/webhooks/1/hook-key",
                "pw123": "https://me:pw123@example.org/x",
                "ya29.abc": "token ya29.abc-def",
                "GOCSPX-zz": "GOCSPX-zz",
                "1//0gRefresh": "sent 1//0gRefresh",
                "abc987": "Authorization: Bearer abc987",
                "hunter2": "{'refresh_token': 'hunter2'}",
                "aaron": "mail to aaron@church.example failed",
                os.path.expanduser("~"): "not there: " + os.path.join(os.path.expanduser("~"), "pic.png")}.items():
            with self.subTest(secret):
                self.assertNotIn(secret, applog.clean(line))
        self.assertIn("discord.com", applog.clean("https://discord.com/api/webhooks/1/hook-key"))

    def test_a_crash_is_written_with_where_it_happened(self):
        try:
            raise RuntimeError("Bearer topsecret")
        except RuntimeError:
            with mock.patch.object(applog, "_old_hook", lambda *a: None):
                sys.excepthook(*sys.exc_info())
        self.assertIn("test_a_crash_is_written", self.text())
        self.assertNotIn("topsecret", self.text())

    def test_an_error_on_the_work_thread_is_written(self):
        def bad():
            raise RuntimeError("worker broke")
        done = threading.Event()
        job = ui._Job(bad)
        job.signals.done.connect(lambda *_: done.set())
        job.run()
        self.assertIn("worker broke", self.text())

    def test_diagnostics_help_and_name_nobody(self):
        applog.LOG.info("a line of the log")
        text = applog.diagnostics(self.store)
        self.assertIn("a line of the log", text)
        self.assertIn("youtube: 1", text)
        for private in ("Our channel", "Sunday Service", "UC1", "cid"):
            self.assertNotIn(private, text)

    def test_a_folder_that_cannot_be_written_does_not_stop_the_app(self):
        applog.stop()
        blocked = os.path.join(self.dir.name, "file")
        open(blocked, "w").close()
        self.assertEqual(applog.start(blocked), "")


@unittest.skipIf(sys.platform == "win32", "it would touch this account's wake task; the release build tests it there")
class QuitTest(unittest.TestCase):
    def test_the_app_stops_cleanly_when_asked_to(self):
        """The real program, started and asked to quit: its exit used to crash Qt."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "config.json"), "w", encoding="utf-8") as fh:
                json.dump({"settings": {"update_check": False, "welcomed": True}}, fh)   # no network
            env = {**os.environ, "STREAM_SCHEDULER_DATA_DIR": folder, "QT_QPA_PLATFORM": "offscreen"}
            quiet = {"env": env, "cwd": root, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
            app = subprocess.Popen([sys.executable, "app.py", "--tray"], **quiet)
            try:
                log = os.path.join(folder, "logs", "stream-scheduler.log")
                for _ in range(150):
                    if os.path.exists(log):
                        break
                    time.sleep(0.2)
                time.sleep(1)   # from the log's first line to listening
                self.assertEqual(subprocess.run([sys.executable, "app.py", "--quit"], timeout=60, **quiet).returncode, 0)
                self.assertEqual(app.wait(30), 0)
            finally:
                if app.poll() is None:
                    app.kill()
                    app.wait()


if __name__ == "__main__":
    unittest.main()
