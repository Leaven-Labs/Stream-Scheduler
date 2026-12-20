import json
import os
import shutil
import tempfile
import unittest

from PySide6.QtGui import QImage

import paths
import pictures
from store import Store


class PicturesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = os.environ.get("STREAM_SCHEDULER_DATA_DIR")
        os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.dir
        self.src = tempfile.mkdtemp()

    def tearDown(self):
        if self.old is None:
            os.environ.pop("STREAM_SCHEDULER_DATA_DIR", None)
        else:
            os.environ["STREAM_SCHEDULER_DATA_DIR"] = self.old
        shutil.rmtree(self.dir, ignore_errors=True)
        shutil.rmtree(self.src, ignore_errors=True)

    def png(self, w, h):
        self.last_png = os.path.join(self.src, f"p{w}x{h}.png")
        image = QImage(w, h, QImage.Format_RGB32)
        image.fill(0x336699 + w)
        self.assertTrue(image.save(self.last_png))
        return self.last_png

    def gif(self):
        path = os.path.join(self.src, "x.gif")
        with open(path, "wb") as fh:
            fh.write(b"GIF89a")
        return path

    def test_add_dedupes_and_survives_the_original_moving(self):
        a = pictures.add(self.png(1280, 720))
        self.assertEqual(pictures.add(self.png(1280, 720)), a)
        self.assertRegex(a, r"^[0-9a-f]{64}\.png$")
        os.remove(self.last_png)
        self.assertTrue(pictures.exists(a))
        self.assertEqual(len(os.listdir(pictures.folder())), 1)

    def test_jpeg_extension_becomes_jpg(self):
        path = os.path.join(self.src, "a.JPEG")
        with open(path, "wb") as fh:
            fh.write(b"abc")
        self.assertTrue(pictures.add(path).endswith(".jpg"))

    def test_path_and_empty(self):
        self.assertEqual(pictures.path(""), "")
        self.assertFalse(pictures.exists(""))
        self.assertTrue(os.path.isabs(pictures.path("x.png")))

    def test_banner_rules(self):
        self.assertEqual(pictures.problem(self.png(2560, 1440), "banner"), "")
        self.assertIn("at least 2048 × 1152", pictures.problem(self.png(1920, 1080), "banner"))
        self.assertIn("16:9", pictures.problem(self.png(2560, 1600), "banner"))
        self.assertIn("JPG or PNG", pictures.problem(self.gif(), "banner"))

    def test_thumbnail_uses_youtube_rules(self):
        self.assertEqual(pictures.problem(self.png(1280, 720), "thumbnail"), "")
        self.assertIn("JPG or PNG", pictures.problem(self.gif(), "thumbnail"))

    def test_tidy_keeps_only_used(self):
        keep, drop = pictures.add(self.png(1280, 720)), pictures.add(self.png(1281, 720))
        other = os.path.join(pictures.folder(), "notes.txt")
        open(other, "w").close()
        settings = {"church_year": {"thumbnails": {"advent": keep}, "banners": {}, "banner_everyday": ""}}
        pictures.tidy(settings)
        self.assertTrue(pictures.exists(keep))
        self.assertFalse(pictures.exists(drop))
        self.assertTrue(os.path.exists(other))

    def test_backup_round_trip_and_old_backup(self):
        store = Store(os.path.join(self.dir, "config.json"))
        name = pictures.add(self.png(1280, 720))
        store.settings["church_year"]["thumbnails"]["advent"] = name
        store.backup(os.path.join(self.dir, "b.json"))
        os.remove(pictures.path(name))
        self.assertEqual(store.restore(os.path.join(self.dir, "b.json")), [])
        self.assertTrue(pictures.exists(name))
        old = {"backup_of": paths.APP_NAME, "data": {"settings": {}}}
        with open(os.path.join(self.dir, "old.json"), "w") as fh:
            json.dump(old, fh)
        self.assertEqual(store.restore(os.path.join(self.dir, "old.json")), [])

    def test_backup_without_pictures_writes_empty_dict(self):
        store = Store(os.path.join(self.dir, "config.json"))
        store.backup(os.path.join(self.dir, "b.json"))
        with open(os.path.join(self.dir, "b.json")) as fh:
            self.assertEqual(json.load(fh)["pictures"], {})

    def test_backup_missing_a_picture_names_the_slot(self):
        store = Store(os.path.join(self.dir, "config.json"))
        data = {"settings": {"church_year": {"thumbnails": {"lent": "a" * 64 + ".png"},
                                             "banners": {"easter": "b" * 64 + ".jpg"},
                                             "banner_everyday": "c" * 64 + ".png"}}}
        with open(os.path.join(self.dir, "m.json"), "w") as fh:
            json.dump({"backup_of": paths.APP_NAME, "data": data, "pictures": {}}, fh)
        self.assertEqual(sorted(store.restore(os.path.join(self.dir, "m.json"))),
                         ["easter", "everyday", "lent"])

    def test_missing_has_no_duplicate_ids_and_keeps_order(self):
        settings = {"church_year": {"thumbnails": {"easter": "a" * 64 + ".png", "lent": "b" * 64 + ".png"},
                                    "banners": {"easter": "c" * 64 + ".jpg"}}}
        self.assertEqual(pictures.missing(settings), ["easter", "lent"])

    def test_restore_ignores_a_pictures_value_that_is_not_a_dict(self):
        store = Store(os.path.join(self.dir, "config.json"))
        for bad in ([], "x", 5):
            with open(os.path.join(self.dir, "n.json"), "w") as fh:
                json.dump({"backup_of": paths.APP_NAME, "data": {"settings": {}}, "pictures": bad}, fh)
            self.assertEqual(store.restore(os.path.join(self.dir, "n.json")), [])

    def test_unpack_refuses_odd_names(self):
        pictures.unpack({"../evil.png": "AAAA", "x.png": "AAAA"})
        self.assertFalse(os.path.exists(os.path.join(pictures.folder(), "..", "evil.png")))
        self.assertEqual(os.listdir(pictures.folder()), [])

    def test_preview_jpeg_is_small_and_keeps_the_proportions(self):
        from PySide6.QtGui import QImage
        data = pictures.preview_jpeg(self.png(1280, 720))
        self.assertTrue(data.startswith(b"\xff\xd8"))
        image = QImage.fromData(data)
        self.assertEqual((image.width(), image.height()), (320, 180))

    def test_preview_jpeg_of_a_small_picture_is_not_enlarged(self):
        from PySide6.QtGui import QImage
        image = QImage.fromData(pictures.preview_jpeg(self.png(160, 90)))
        self.assertEqual((image.width(), image.height()), (160, 90))

    def test_preview_jpeg_paints_transparent_areas_white(self):
        from PySide6.QtGui import QImage
        path = os.path.join(self.src, "clear.png")
        image = QImage(40, 40, QImage.Format_ARGB32)
        image.fill(0)   # fully transparent
        self.assertTrue(image.save(path))
        corner = QImage.fromData(pictures.preview_jpeg(path)).pixelColor(0, 0)
        self.assertTrue(min(corner.red(), corner.green(), corner.blue()) > 240)

    def test_preview_jpeg_of_a_missing_or_unreadable_file_is_none(self):
        self.assertIsNone(pictures.preview_jpeg(os.path.join(self.src, "gone.png")))
        self.assertIsNone(pictures.preview_jpeg(self.gif()))


if __name__ == "__main__":
    unittest.main()
