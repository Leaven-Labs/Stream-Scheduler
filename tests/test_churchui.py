import os
import shutil
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage

import churchui
import pictures
import ui
from store import Store

APP = ui.start_app(["test"])


class ChurchUiTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = os.environ.get("STREAM_SCHEDULER_DATA_DIR")
        os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.dir
        self.src = tempfile.mkdtemp()
        self.store = Store(os.path.join(self.dir, "config.json"))
        self.asked = []

    def tearDown(self):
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
