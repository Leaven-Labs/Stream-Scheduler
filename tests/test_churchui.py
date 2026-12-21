import os
import shutil
import tempfile
from datetime import datetime
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage

import churchui
import dialogs
import engine
import pictures
import ui
from store import Store

APP = ui.start_app(["test"])


def dispose_windows():
    """Close every window a test made, so none outlives the test or Qt itself: wait for background work
    (a main window made with background=True starts its own checks), stop the main window's timer, and
    delete the windows now rather than at Python's exit, where Qt may already be gone."""
    from PySide6.QtCore import QEvent, QThreadPool
    QThreadPool.globalInstance().waitForDone(10000)
    APP.processEvents()
    for window in APP.topLevelWidgets():
        timer = getattr(window, "timer", None)
        if timer is not None:
            timer.stop()
        window.hide()
        window.deleteLater()
    APP.sendPostedEvents(None, QEvent.DeferredDelete)
    QThreadPool.globalInstance().waitForDone(10000)


def tearDownModule():
    dispose_windows()


class ChurchUiTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = os.environ.get("STREAM_SCHEDULER_DATA_DIR")
        os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.dir
        self.src = tempfile.mkdtemp()
        self.store = Store(os.path.join(self.dir, "config.json"))
        self.asked = []

    def tearDown(self):
        dispose_windows()   # before the data folder goes: a window's background work may still use it
        if self.old is None:
            os.environ.pop("STREAM_SCHEDULER_DATA_DIR", None)
        else:
            os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.old
        shutil.rmtree(self.dir, ignore_errors=True)
        shutil.rmtree(self.src, ignore_errors=True)

    def png(self, w, h, shade=0):
        self.last_png = os.path.join(self.src, f"p{w}x{h}-{shade}.png")
        image = QImage(w, h, QImage.Format_RGB32)
        image.fill(0x336699 + w + shade)
        self.assertTrue(image.save(self.last_png))
        return self.last_png

    def section(self, answer=True):
        section = churchui.ChurchYearSection(self.store, lambda: None)
        section.confirm = lambda title, text: self.asked.append(text) or answer
        return section

    def church(self):
        return self.store.settings["church_year"]

    def youtube(self, *ids):
        for i in ids:
            self.store.destinations.append({"id": i, "kind": "youtube", "name": f"Channel {i}"})

    def test_changing_tradition_keeps_shared_slots(self):
        cy = {"thumbnails": {"advent": "a.png", "reformation": "r.png"}, "banners": {"advent": "b.png"}}
        self.assertEqual(churchui.drop_on_change("lutheran3", "catholic", {"church_year": cy}), ["Reformation"])

    def test_nothing_to_drop_without_pictures_or_tradition(self):
        self.assertEqual(churchui.drop_on_change("", "catholic", {"church_year": {}}), [])
        cy = {"thumbnails": {"advent": "a.png"}}
        self.assertEqual(churchui.drop_on_change("lutheran3", "", {"church_year": cy}), [])

    def test_section_builds_and_saves(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        self.assertEqual(self.church()["tradition"], "lutheran3")
        self.assertEqual(section.choose("advent", "thumbnail", self.png(1280, 720)), "")
        self.assertRegex(self.church()["thumbnails"]["advent"], r"\.png$")
        self.assertTrue(pictures.exists(self.church()["thumbnails"]["advent"]))
        bad = self.png(1280, 720)
        reason = section.choose("advent", "banner", bad)
        self.assertEqual(reason, pictures.problem(bad, "banner"))
        self.assertTrue(reason)
        self.assertNotIn("advent", self.church()["banners"])

    def test_banner_and_everyday_saved(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        self.assertEqual(section.choose("advent", "banner", self.png(2560, 1440)), "")
        self.assertIn("advent", self.church()["banners"])
        self.assertEqual(section.choose("everyday", "banner", self.png(2560, 1440, 1)), "")
        self.assertTrue(self.church()["banner_everyday"])

    def test_clear_removes_picture_and_file(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        section.choose("advent", "thumbnail", self.png(1280, 720))
        name = self.church()["thumbnails"]["advent"]
        section.clear("advent", "thumbnail")
        self.assertNotIn("advent", self.church()["thumbnails"])
        self.assertFalse(pictures.exists(name))

    def test_empty_feast_says_what_it_uses(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        self.assertEqual(section.cell_text("christmas_day", "thumbnail"), "Uses Christmas's picture")
        self.assertEqual(section.cell_text("lent", "banner"), "Banner stays as it is")
        self.assertEqual(section.cell_text("lent", "thumbnail"), "Uses each schedule's own thumbnail")
        self.assertEqual(section.cell_text("everyday", "thumbnail"), "—")
        self.assertEqual(section.cell_text("everyday", "banner"), "Banner stays as it is")

    def test_season_banner_uses_everyday_when_set(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        section.choose("everyday", "banner", self.png(2560, 1440))
        self.assertEqual(section.cell_text("lent", "banner"), "Uses the everyday banner")

    def test_missing_file_is_named(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        self.church()["thumbnails"]["lent"] = "0" * 64 + ".png"
        section.rebuild()
        self.assertEqual(section.cell_text("lent", "thumbnail"), "The picture is missing")

    def test_epiphany_feast_is_under_epiphany(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        self.assertEqual(section.cell_text("epiphany_day", "thumbnail"), "Uses Epiphany's picture")

    def test_changing_tradition_asks_and_drops(self):
        section = self.section(answer=True)
        section.picker.set_value("lutheran3", "new")
        section.choose("advent", "thumbnail", self.png(1280, 720))
        section.choose("reformation", "thumbnail", self.png(1280, 720, 1))
        keep, gone = self.church()["thumbnails"]["advent"], self.church()["thumbnails"]["reformation"]
        section.picker.set_value("catholic", "new")
        self.assertIn("Reformation", self.asked[0])
        self.assertIn("Roman Catholic", self.asked[0])
        self.assertEqual(self.church()["tradition"], "catholic")
        self.assertEqual(self.church()["thumbnails"], {"advent": keep})
        self.assertTrue(pictures.exists(keep))
        self.assertFalse(pictures.exists(gone))

    def test_declining_keeps_everything(self):
        section = self.section(answer=False)
        section.picker.set_value("lutheran3", "new")
        section.choose("reformation", "thumbnail", self.png(1280, 720))
        section.picker.set_value("catholic", "new")
        self.assertEqual(self.church()["tradition"], "lutheran3")
        self.assertIn("reformation", self.church()["thumbnails"])
        self.assertEqual(section.picker.value(), ("lutheran3", "new"))

    def test_no_question_when_nothing_is_lost(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        section.choose("advent", "thumbnail", self.png(1280, 720))
        section.picker.set_value("anglican", "new")
        self.assertEqual(self.asked, [])

    def test_not_set_hides_table(self):
        section = self.section()
        self.assertFalse(section.table_shown())
        self.assertIn("Choose your church's calendar", section.sentence.text())
        section.picker.set_value("lutheran3", "new")
        self.assertTrue(section.table_shown())
        self.assertIn("This year", section.year.text())
        self.assertIn("Advent", section.year.text())

    def test_orthodox_sub_choice(self):
        section = self.section()
        section.picker.set_value("orthodox", "old")
        self.assertEqual(self.church()["orthodox_calendar"], "old")
        self.assertEqual(section.picker.value(), ("orthodox", "old"))
        self.assertTrue(section.picker.calendar_shown())
        section.picker.set_value("lutheran3", "new")
        self.assertFalse(section.picker.calendar_shown())

    def test_banner_switch_one_channel(self):
        self.youtube("y1")
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        section.banner_switch.setChecked(True)
        self.assertEqual(self.church()["banner_channels"], ["y1"])
        section.banner_switch.setChecked(False)
        self.assertEqual(self.church()["banner_channels"], [])

    def test_banner_switch_many_channels(self):
        self.youtube("y1", "y2")
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        section.banner_switch.setChecked(True)
        self.assertEqual(sorted(self.church()["banner_channels"]), ["y1", "y2"])
        section.channel_boxes["y2"].setChecked(False)
        self.assertEqual(self.church()["banner_channels"], ["y1"])

    def test_banner_switch_disabled_without_youtube(self):
        section = self.section()
        section.picker.set_value("lutheran3", "new")
        self.assertFalse(section.banner_switch.isEnabled())
        self.assertEqual(section.banner_hint.text(), "Connect a YouTube channel first.")

    def test_names_for_restore(self):
        names = churchui.slot_names("lutheran3")
        self.assertEqual(names["advent"], "Advent")
        self.assertEqual(names["everyday"], "Everyday banner")


if __name__ == "__main__":
    unittest.main()


class ChurchDialogsTest(ChurchUiTest):
    """Schedule window, stream window and preview."""

    def tradition(self, name="lutheran3"):
        self.church()["tradition"] = name

    def item(self, schedule, when=None):
        from datetime import datetime
        import recurrence
        when = when or datetime(2031, 12, 7, 10, 0)   # Second Sunday in Advent
        return {"schedule": schedule, "when": when, "date": recurrence.date_key(when), "targets": [],
                "church": None, "picture_why": ""}

    def schedule(self, **more):
        return {"id": "s1", "name": "Sunday Service", "enabled": True, "weekdays": [6], "time": "10:00",
                "lead_days": 1, "create_time": "09:00", "title": "Sunday - {date}", "description": "",
                "date_format": "long", "destinations": [], "overrides": {}, **more}

    def test_new_schedule_follows_when_tradition_set(self):
        self.tradition()
        self.assertTrue(dialogs.ScheduleDialog(None, self.store).value()["follow_church_year"])

    def test_a_new_one_time_schedule_does_not_follow_the_church_year(self):
        self.tradition()
        dialog = dialogs.ScheduleDialog(None, self.store)
        dialog.repeat.buttons["once"].click()
        self.assertFalse(dialog.value()["follow_church_year"])   # its own thumbnail wins, e.g. Thanksgiving Eve
        dialog.repeat.buttons["weekly"].click()
        self.assertTrue(dialog.value()["follow_church_year"])

    def test_the_users_own_choice_is_kept_when_the_kind_changes(self):
        self.tradition()
        dialog = dialogs.ScheduleDialog(None, self.store)
        dialog.repeat.buttons["once"].click()
        dialog.church.click()                 # the user wants it on for this one-time stream
        dialog.repeat.buttons["weekly"].click()
        dialog.repeat.buttons["once"].click()
        self.assertTrue(dialog.value()["follow_church_year"])

    def test_an_existing_schedule_keeps_its_choice_when_the_kind_changes(self):
        self.tradition()
        dialog = dialogs.ScheduleDialog(None, self.store, self.schedule(follow_church_year=True))
        dialog.repeat.buttons["once"].click()
        self.assertTrue(dialog.value()["follow_church_year"])

    def test_copy_opens_a_new_schedule_and_saves_only_when_accepted(self):
        import mainwindow
        from unittest import mock
        from vault import MemoryVault
        original = self.schedule(once="2026-11-25", weekdays=[], follow_church_year=False, thumbnail="/x/thanks.png",
                                 overrides={"2026-11-25": {"note": "with choir"}})
        self.store.schedules.append(original)
        window = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
        page = window.pages[[p[0] for p in window.PAGES].index("schedules")]
        opened = []

        def run(dialog, accept):
            opened.append(dialog)
            return accept

        with mock.patch.object(dialogs.ScheduleDialog, "exec", lambda d: run(d, 0)):
            page.copy(original)
        self.assertEqual(len(self.store.schedules), 1)          # cancelled: nothing saved
        copy = opened[0].schedule
        self.assertEqual(opened[0].windowTitle(), "Copy of schedule")
        self.assertNotEqual(copy["id"], original["id"])
        self.assertEqual(copy["name"], "Sunday Service (copy)")
        self.assertEqual(copy["overrides"], {})
        self.assertEqual((copy["thumbnail"], copy["follow_church_year"], copy["once"]),
                         ("/x/thanks.png", False, "2026-11-25"))
        with mock.patch.object(dialogs.ScheduleDialog, "exec", lambda d: run(d, 1)):
            page.copy(original)
        self.assertEqual(len(self.store.schedules), 2)
        self.assertEqual(self.store.schedules[0], original)     # the original is untouched
        self.assertNotEqual(self.store.schedules[1]["id"], original["id"])

    def test_new_schedule_without_tradition_is_off_and_disabled(self):
        dialog = dialogs.ScheduleDialog(None, self.store)
        self.assertFalse(dialog.value()["follow_church_year"])
        self.assertFalse(dialog.church.isEnabled())
        self.assertEqual(dialog.church_line.text(), "Choose your church's calendar in Settings first.")

    def test_existing_schedule_keeps_off(self):
        self.tradition()
        dialog = dialogs.ScheduleDialog(None, self.store, self.schedule())
        self.assertFalse(dialog.value()["follow_church_year"])
        self.assertTrue(dialog.church.isEnabled())
        self.assertIn("Uses the picture of the season or feast day", dialog.church_line.text())

    def test_existing_schedule_on_keeps_on(self):
        self.tradition()
        dialog = dialogs.ScheduleDialog(None, self.store, self.schedule(follow_church_year=True))
        self.assertTrue(dialog.value()["follow_church_year"])

    def test_stream_switch_saved_only_when_different(self):
        self.tradition()
        dialog = dialogs.OverrideDialog(None, self.store, self.item(self.schedule(follow_church_year=True)))
        self.assertTrue(dialog.church.isChecked())
        dialog.save()
        self.assertNotIn("church_year", dialog.result)
        dialog = dialogs.OverrideDialog(None, self.store, self.item(self.schedule(follow_church_year=True)))
        dialog.church.setChecked(False)
        dialog.save()
        self.assertIs(dialog.result["church_year"], False)

    def test_stream_switch_on_for_schedule_that_is_off(self):
        self.tradition()
        dialog = dialogs.OverrideDialog(None, self.store, self.item(self.schedule()))
        self.assertFalse(dialog.church.isChecked())
        dialog.church.setChecked(True)
        dialog.save()
        self.assertIs(dialog.result["church_year"], True)

    def test_stream_line_follows_the_switch(self):
        self.tradition()
        self.church()["thumbnails"] = {}
        dialog = dialogs.OverrideDialog(None, self.store, self.item(self.schedule()))
        off = dialog.church_line.text()
        dialog.church.setChecked(True)
        on = dialog.church_line.text()
        self.assertIn("Advent", on)
        self.assertIn("·", on)
        self.assertNotEqual(off, on)

    def test_stream_without_tradition_hides_switch(self):
        dialog = dialogs.OverrideDialog(None, self.store, self.item(self.schedule()))
        dialog.show()
        self.assertFalse(dialog.church.isVisible())
        self.assertFalse(dialog.church_line.isVisible())
        dialog.save()
        self.assertNotIn("church_year", dialog.result)

    def test_reset_button_shows_for_church_override(self):
        self.tradition()
        schedule = self.schedule(overrides={"2031-12-07": {"church_year": True}})
        dialog = dialogs.OverrideDialog(None, self.store, self.item(schedule))
        self.assertTrue(any(b.text() == "Use the schedule's own again" for b in dialog.findChildren(type(ui.button("x")))))

    def test_variable_buttons_church_row(self):
        def names(church):
            holder = dialogs.QLineEdit()
            layout = dialogs.variable_row(holder, church)
            box = dialogs.QWidget()
            box.setLayout(layout)
            return [b.text() for b in box.findChildren(type(ui.button("x")))]
        self.assertNotIn("{season}", names(False))
        self.assertEqual(names(True)[-2:], ["{season}", "{feast}"])

    def test_preview_shows_picture_only_when_it_loads(self):
        from PySide6.QtWidgets import QLabel
        self.tradition()
        self.youtube("yt")
        schedule = self.schedule(destinations=["yt"], thumbnail=self.png(1280, 720))
        dialog = dialogs.PreviewDialog(None, self.store, schedule)
        pics = [l for l in dialog.findChildren(QLabel) if l.pixmap() is not None and not l.pixmap().isNull()]
        self.assertTrue(pics)
        self.assertLessEqual(pics[0].pixmap().width(), 160)
        schedule = self.schedule(destinations=["yt"], thumbnail=os.path.join(self.src, "gone.png"))
        dialog = dialogs.PreviewDialog(None, self.store, schedule)
        self.assertFalse([l for l in dialog.findChildren(QLabel) if l.pixmap() is not None and not l.pixmap().isNull()])

    def test_schedule_without_tradition_keeps_stored_follow(self):
        dialog = dialogs.ScheduleDialog(None, self.store, self.schedule(follow_church_year=True))
        self.assertTrue(dialog.value()["follow_church_year"])

    def test_override_without_tradition_keeps_church_year(self):
        schedule = self.schedule(follow_church_year=True, overrides={"2031-12-07": {"church_year": False}})
        dialog = dialogs.OverrideDialog(None, self.store, self.item(schedule))
        dialog.save()
        self.assertIs(dialog.result.get("church_year"), False)


class ChurchTagTest(ChurchUiTest):
    def item(self, follow=True, thumbnails=None, tradition="lutheran3"):
        import mainwindow
        self.store.settings["church_year"] = {"tradition": tradition, "thumbnails": thumbnails or {}}
        self.store.schedules[:] = [{"id": "s1", "name": "Sunday Service", "enabled": True, "weekdays": [6],
                                    "time": "08:00", "lead_days": 1, "create_time": "09:00", "title": "T",
                                    "description": "", "date_format": "long", "destinations": [],
                                    "overrides": {}, "follow_church_year": follow}]
        schedule = self.store.schedules[0]
        found = engine.find(self.store, schedule["id"], "2026-12-13", now=datetime(2026, 12, 10, 9))
        return mainwindow, found

    def test_tag_texts(self):
        mw, found = self.item(tradition="")
        self.assertEqual(mw.church_tag(found), "")
        slot = pictures.add(self.png(32, 18))
        mw, found = self.item(thumbnails={"advent": slot})
        self.assertEqual(mw.church_tag(found), "Third Sunday in Advent  ·  Advent picture")
        mw, found = self.item(follow=False, thumbnails={"advent": slot})
        self.assertEqual(mw.church_tag(found), "Third Sunday in Advent")


class PageRedrawTest(ChurchUiTest):
    """The once-a-minute check finishing while the Windows file window is open must not break choosing a
    picture (the 0.0.9 crash when adding church year pictures)."""

    def settings_window(self):
        import mainwindow
        from vault import MemoryVault
        self.store.settings["church_year"]["tradition"] = "lutheran3"
        self.store.settings["welcomed"] = True
        window = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
        window.show_page([p[0] for p in window.PAGES].index("settings"))
        return window

    @staticmethod
    def deleted_later():
        from PySide6.QtCore import QEvent
        APP.sendPostedEvents(None, QEvent.DeferredDelete)   # what the file window's own event loop does

    def test_the_minute_check_does_not_redraw_the_settings_page(self):
        import shiboken6
        window = self.settings_window()
        section = window.findChild(churchui.ChurchYearSection)
        window.worked([], None)
        self.deleted_later()
        self.assertTrue(shiboken6.isValid(section))

    def test_a_picture_chosen_while_the_page_was_redrawn_is_saved_and_shown(self):
        from unittest import mock
        from PySide6.QtWidgets import QFileDialog
        window = self.settings_window()
        section = window.findChild(churchui.ChurchYearSection)
        path = self.png(1280, 720)
        settings_page = window.pages[[p[0] for p in window.PAGES].index("settings")]

        def file_window(parent, *args, **kwargs):
            settings_page.refresh()   # anything that redraws the page while the file window is open
            self.deleted_later()
            return path, ""

        with mock.patch.object(QFileDialog, "getOpenFileName", file_window):
            section.pick("advent", "thumbnail")   # must not raise
        self.assertRegex(self.church()["thumbnails"]["advent"], r"\.png$")
        shown = window.findChild(churchui.ChurchYearSection)
        self.assertNotEqual(shown.cell_text("advent", "thumbnail"), "Uses each schedule's own thumbnail")


class ElidedChipTest(ChurchUiTest):
    def test_a_long_tag_is_cut_at_the_right_and_whole_in_the_tooltip(self):
        from PySide6.QtWidgets import QWidget, QHBoxLayout
        tag = "Third Sunday in Advent  ·  Advent picture (the Christmas Eve picture is missing)"
        host = QWidget()
        row = QHBoxLayout(host)
        chip = ui.elided_chip(tag, "", tag)
        row.addWidget(chip)
        row.addStretch(1)
        host.resize(180, 40)
        host.show()
        APP.processEvents()
        self.assertTrue(chip.text().endswith("…"), chip.text())
        self.assertTrue(chip.text().startswith("Third Sunday"))
        self.assertLessEqual(chip.width(), 180)
        self.assertEqual(chip.toolTip(), tag)
        host.resize(1200, 40)
        APP.processEvents()
        self.assertEqual(chip.text(), tag)   # room again: the whole text
        host.close()


class WelcomeTest(ChurchUiTest):
    def welcome(self, opened=None):
        return churchui.WelcomeDialog(None, self.store, opened or (lambda: None))

    def test_a_fresh_store_gets_the_welcome(self):
        import mainwindow
        self.assertTrue(mainwindow.should_welcome(self.store))

    def test_an_old_backup_gets_the_welcome(self):
        import mainwindow
        path = os.path.join(self.dir, "old.json")
        self.welcome().finish()
        self.store.backup(path)
        self.store.restore(path)
        self.assertFalse(mainwindow.should_welcome(self.store))   # a backup made after the welcome says so
        import json
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
        del saved["data"]["settings"]["welcomed"]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(saved, fh)
        self.store.restore(path)
        self.assertTrue(mainwindow.should_welcome(self.store))

    def test_finishing_saves_the_calendar_and_counts_as_seen(self):
        import mainwindow
        dialog = self.welcome()
        dialog.picker.set_value("lutheran3")
        self.assertEqual(dialog.finish(), "")
        self.assertEqual(self.church()["tradition"], "lutheran3")
        self.assertFalse(mainwindow.should_welcome(self.store))
        self.assertTrue(Store(self.store.path).settings["welcomed"])

    def test_closing_counts_as_seen_and_changes_nothing_else(self):
        import mainwindow
        dialog = self.welcome()
        dialog.picker.set_value("lutheran3")
        dialog.reject()
        self.assertFalse(mainwindow.should_welcome(self.store))
        self.assertEqual(self.church()["tradition"], "")

    def test_not_set_may_go_on(self):
        dialog = self.welcome()
        dialog.go(1)
        dialog.next()
        self.assertEqual(dialog.stack.currentIndex(), 2)
        self.assertEqual(dialog.error.text(), "")
        self.assertEqual(dialog.forward.text(), "Finish")

    def test_connect_button_only_without_a_youtube_channel(self):
        calls = []
        dialog = self.welcome(lambda: calls.append(1))
        self.assertFalse(dialog.connect_button.isHidden())
        dialog.connect_button.click()
        self.assertEqual(calls, [1])
        self.youtube("a")
        self.assertTrue(self.welcome().connect_button.isHidden())

    def test_the_welcome_waits_for_the_unattended_guide(self):
        import mainwindow
        from unittest import mock
        from vault import MemoryVault
        order = []

        def guide(wizard):
            order.append("guide start")
            APP.processEvents()   # the queued welcome fires while the guide is open
            order.append("guide end")
            return 0

        window = mainwindow.MainWindow(self.store, MemoryVault(), background=True)
        with mock.patch.object(churchui.WelcomeDialog, "exec", lambda d: order.append("welcome") or 0), \
                mock.patch("mainwindow.UnattendedWizard") as wizard, mock.patch("mainwindow.winsetup.supported",
                                                                               return_value=True):
            wizard.return_value.exec.side_effect = lambda: guide(None)
            window.open_unattended()
            APP.processEvents()
        window.hide()
        self.assertEqual(order, ["guide start", "guide end", "welcome"])
        self.assertFalse(window.unattended_open)

    def test_a_second_unattended_launch_shows_the_open_guide(self):
        import mainwindow
        from unittest import mock
        from vault import MemoryVault
        order, inside = [], []

        def guide():
            order.append("guide start")
            window.open_unattended()   # the running copy is told "unattended" again
            inside.append(window.unattended_open)
            APP.processEvents()        # the welcome must not appear over the guide
            order.append("guide end")
            return 0

        window = mainwindow.MainWindow(self.store, MemoryVault(), background=True)
        with mock.patch.object(churchui.WelcomeDialog, "exec", lambda d: order.append("welcome") or 0), \
                mock.patch("mainwindow.UnattendedWizard") as wizard, mock.patch("mainwindow.winsetup.supported",
                                                                               return_value=True):
            wizard.return_value.exec.side_effect = guide
            window.open_unattended()
            APP.processEvents()
        window.hide()
        self.assertEqual(wizard.call_count, 1)
        wizard.return_value.raise_.assert_called()
        self.assertEqual(inside, [True])
        self.assertEqual(order, ["guide start", "guide end", "welcome"])
        self.assertFalse(window.unattended_open)

    def test_tray_message_for_a_made_entry_carries_the_picture(self):
        import mainwindow
        from unittest import mock
        from PySide6.QtGui import QIcon, QPixmap
        from vault import MemoryVault
        path = os.path.join(self.dir, "pic.png")
        pix = QPixmap(40, 20)
        pix.fill()
        pix.save(path)
        window = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
        window.tray = mock.Mock()
        made = {"kind": "youtube", "status": "created", "title": "Sunday", "picture": path}
        window.worked([made], None)
        args = window.tray.showMessage.call_args[0]
        self.assertEqual(args[0], "Stream scheduled")
        self.assertIsInstance(args[2], QIcon)
        self.assertFalse(args[2].isNull())
        window.tray.reset_mock()
        window.worked([dict(made, picture=os.path.join(self.dir, "gone.png"))], None)
        args = window.tray.showMessage.call_args[0]
        self.assertEqual(args[2], mainwindow.QSystemTrayIcon.Information)

    def test_tray_message_does_not_show_a_picture_youtube_refused(self):
        import mainwindow
        from unittest import mock
        from PySide6.QtGui import QPixmap
        from vault import MemoryVault
        path = os.path.join(self.dir, "pic.png")
        pix = QPixmap(40, 20)
        pix.fill()
        pix.save(path)
        window = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
        window.tray = mock.Mock()
        made = {"kind": "youtube", "status": "created", "title": "Sunday", "picture": path, "picture_ok": False}
        window.worked([made], None)
        args = window.tray.showMessage.call_args[0]
        self.assertEqual(args[2], mainwindow.QSystemTrayIcon.Information)
        self.assertTrue(args[1].endswith(" YouTube did not take its picture."))

    def test_tray_picture_is_the_youtube_entrys_not_another_kinds(self):
        import mainwindow
        from unittest import mock
        from PySide6.QtGui import QIcon, QPixmap
        from vault import MemoryVault
        path = os.path.join(self.dir, "pic.png")
        pix = QPixmap(40, 20)
        pix.fill()
        pix.save(path)
        window = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
        window.tray = mock.Mock()
        site = {"kind": "wordpress", "status": "created", "title": "Sunday"}
        video = {"kind": "youtube", "status": "created", "title": "Sunday", "picture": path, "picture_ok": True}
        window.worked([site, video], None)
        self.assertIsInstance(window.tray.showMessage.call_args[0][2], QIcon)

    def test_window_shows_it_once_only_when_visible_and_in_the_background(self):
        import mainwindow
        from unittest import mock
        from vault import MemoryVault
        shown = []
        with mock.patch.object(churchui.WelcomeDialog, "exec", lambda d: shown.append(d) or 0):
            quiet = mainwindow.MainWindow(self.store, MemoryVault(), background=False)
            quiet.show()
            APP.processEvents()
            self.assertEqual(shown, [])
            window = mainwindow.MainWindow(self.store, MemoryVault(), background=True)
            APP.processEvents()
            self.assertEqual(shown, [])   # not shown yet: nobody can see it
            window.show()
            APP.processEvents()
            self.assertEqual(len(shown), 1)
            window.hide()
            window.show()
            APP.processEvents()
            self.assertEqual(len(shown), 1)
            window.hide()
            quiet.hide()
