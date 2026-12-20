"""Settings -> Church year: the denomination chooser (shared with the first-run welcome) and the table
of season and feast day pictures. The calendar itself is churchyear.py; the picture files are pictures.py."""
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QSizePolicy,
                               QVBoxLayout, QWidget)

import shiboken6

import churchyear
import pictures
import ui
import wizards

EVERYDAY = "everyday"
PREVIEW = (64, 36)
CELL_WIDTH = 190
NOT_SET = "Not set"
PICK_NOTHING = "Choose your church's calendar to give each season and feast day its own picture."
CALENDARS = [("new", "New calendar"), ("old", "Old calendar")]
THUMBNAIL_HINT = "Stream thumbnail: a JPG or PNG up to 2 MB, 1280 × 720 pixels is best."
BANNER_HINT = ("Channel banner: a JPG or PNG up to 6 MB, 16:9 and at least 2048 × 1152 pixels. YouTube shows only "
               "the middle strip (about 1235 × 338) on every screen, so keep text and logos there.")


def tradition_label(tradition):
    return dict(churchyear.TRADITIONS).get(tradition, NOT_SET)


def slot_names(tradition):
    """slot id -> the name the user sees, seasons and feast days, plus "everyday"."""
    names = {EVERYDAY: "Everyday banner"}
    for season in churchyear.slots(tradition):
        names[season["id"]] = season["name"]
        for feast in season["feasts"]:
            names[feast["id"]] = feast["name"]
    return names


def _dropped(old, new, settings):
    """(id, name) of the slots of `old` holding a picture that `new` does not have."""
    if not old or not new:   # "Not set" keeps the pictures, asleep, for when a calendar is chosen again
        return []
    church = settings.get("church_year") or {}
    held = {**(church.get("thumbnails") or {}), **(church.get("banners") or {})}
    held = {slot for slot, name in held.items() if name}
    keep = set(slot_names(new))
    return [(slot, name) for slot, name in slot_names(old).items() if slot in held and slot not in keep]


def drop_on_change(old, new, settings):
    """Names of the slots holding a picture that tradition `new` does not have."""
    return [name for _, name in _dropped(old, new, settings)]


class TraditionPicker(QWidget):
    """The church calendar to follow: a list, and for Orthodox the choice of New or Old calendar."""
    changed = Signal()

    def __init__(self, tradition="", calendar="new"):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.combo = QComboBox()
        self.combo.setMinimumWidth(280)
        for key, text in [("", NOT_SET)] + churchyear.TRADITIONS:
            self.combo.addItem(text, key)
        self.calendar = ui.Segments(CALENDARS, calendar)
        row.addWidget(self.combo)
        row.addWidget(self.calendar)
        self.load(tradition, calendar)
        self.combo.activated.connect(lambda _=0: self._edited())
        self.calendar.changed.connect(lambda key: self._edited())

    def _edited(self):
        self.calendar.setVisible(self.value()[0] == "orthodox")
        self.changed.emit()

    def load(self, tradition, calendar="new"):
        """Show a choice without announcing it."""
        self.combo.setCurrentIndex(max(0, self.combo.findData(tradition or "")))
        calendar = calendar if calendar in dict(CALENDARS) else "new"
        for key, button in self.calendar.buttons.items():
            button.setChecked(key == calendar)
        self.calendar.setVisible(tradition == "orthodox")

    def set_value(self, tradition, calendar="new"):
        self.load(tradition, calendar)
        self.changed.emit()

    def value(self):
        calendar = next((k for k, b in self.calendar.buttons.items() if b.isChecked()), "new")
        return self.combo.currentData() or "", calendar

    def calendar_shown(self):
        return not self.calendar.isHidden()


def save_picture(store, slot, kind, path):
    """Copy a picture into the app's folder and use it for a slot ("everyday" for the everyday banner), then
    save. Returns why it cannot be used ("" when it is saved). Needs no window, so it works even when the
    section that asked was redrawn meanwhile."""
    reason = pictures.problem(path, kind)
    if reason:
        return reason
    church = store.settings["church_year"]
    name = pictures.add(path)
    if kind == "banner" and slot == EVERYDAY:
        church["banner_everyday"] = name
    else:
        church["thumbnails" if kind == "thumbnail" else "banners"][slot] = name
    pictures.tidy(store.settings)
    store.save()
    return ""


class ChurchYearSection(QWidget):
    """The Settings section. Everything it changes is saved at once into store.settings["church_year"]."""

    def __init__(self, store, on_change):
        super().__init__()
        self.store = store
        self.on_change = on_change
        self.open = set()   # the seasons whose feast days are showing
        self.confirm = lambda title, text: ui.ask(self, title, text)
        church = self.church
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        outer.addWidget(ui.label("CHURCH YEAR", "caps"))
        card = ui.card()
        self.box = QVBoxLayout(card)
        self.box.setContentsMargins(18, 10, 18, 12)
        self.box.setSpacing(8)
        outer.addWidget(card)
        self.picker = TraditionPicker(church.get("tradition") or "", church.get("orthodox_calendar") or "new")
        self.picker.changed.connect(self.picked)
        head = QHBoxLayout()
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(ui.label("Denomination", "strong"))
        words.addWidget(ui.label("Streams get the picture of their season or feast day, from your own pictures.",
                                 "small", wrap=True))
        head.addLayout(words, 1)
        head.addWidget(self.picker, 0, Qt.AlignVCenter)
        self.box.addLayout(head)
        self.lower = QVBoxLayout()
        self.lower.setSpacing(8)
        self.box.addLayout(self.lower)
        self.rebuild()

    church = property(lambda self: self.store.settings["church_year"])

    # ---- what a cell says -----------------------------------------------------------------

    def _structure(self):
        seasons = churchyear.slots(self.church.get("tradition") or "")
        parent = {f["id"]: s for s in seasons for f in s["feasts"]}
        return seasons, parent

    def cell_text(self, slot, kind):
        """The words of a cell: what an empty slot uses, "The picture is missing", "—"; "" when a picture shows."""
        church = self.church
        seasons, parent = self._structure()
        if slot == EVERYDAY and kind == "thumbnail":
            return "—"
        if slot in parent and kind == "banner":
            return ""
        name = (church["thumbnails"] if kind == "thumbnail" else church["banners"] if slot != EVERYDAY
                else {EVERYDAY: church.get("banner_everyday")}).get(slot) or ""
        if name:
            return "" if pictures.exists(name) else "The picture is missing"
        if kind == "thumbnail":
            return f"Uses {parent[slot]['name']}'s picture" if slot in parent else "Uses each schedule's own thumbnail"
        if slot != EVERYDAY and church.get("banner_everyday"):
            return "Uses the everyday banner"
        return "Banner stays as it is"

    def _file(self, slot, kind):
        church = self.church
        if kind == "banner" and slot == EVERYDAY:
            return church.get("banner_everyday") or ""
        return ((church["thumbnails"] if kind == "thumbnail" else church["banners"]).get(slot)) or ""

    # ---- changing things ------------------------------------------------------------------

    def _save(self):
        pictures.tidy(self.store.settings)
        self.store.save()
        self.on_change()

    def picked(self):
        tradition, calendar = self.picker.value()
        church = self.church
        old = church.get("tradition") or ""
        if tradition != old:
            lost = _dropped(old, tradition, self.store.settings)
            if lost and not self.confirm(
                    "Church year", f"These pictures are not used by {tradition_label(tradition)} and will be "
                                   f"removed: {', '.join(name for _, name in lost)}. Go on?"):
                self.picker.load(old, church.get("orthodox_calendar") or "new")
                return
            for slot, _ in lost:
                church["thumbnails"].pop(slot, None)
                church["banners"].pop(slot, None)
        church["tradition"] = tradition
        church["orthodox_calendar"] = calendar
        self._save()
        self.rebuild()

    def choose(self, slot, kind, path):
        """Use a picture for a slot. Returns why it cannot be used ("" when it is saved)."""
        reason = save_picture(self.store, slot, kind, path)
        if not reason:
            self.on_change()
            self.rebuild()
        return reason

    def clear(self, slot, kind):
        if kind == "banner" and slot == EVERYDAY:
            self.church["banner_everyday"] = ""
        else:
            self.church["thumbnails" if kind == "thumbnail" else "banners"].pop(slot, None)
        self._save()
        self.rebuild()

    def pick(self, slot, kind):
        # The file window belongs to the main window, not to this section: while it is open the page may be
        # redrawn, which deletes this section (and, on Windows, would take the file window's parent with it).
        window, store, on_change = self.window(), self.store, self.on_change
        path, _ = QFileDialog.getOpenFileName(window, "Choose a picture", "", "Pictures (*.png *.jpg *.jpeg)")
        if not path:
            return
        if shiboken6.isValid(self):
            reason = self.choose(slot, kind, path)
        else:   # redrawn meanwhile: save the picture all the same, and show it in the section that is there now
            reason = save_picture(store, slot, kind, path)
            if not reason:
                on_change()
                shown = window.findChild(ChurchYearSection) if shiboken6.isValid(window) else None
                if shown is not None:
                    shown.rebuild()
        if reason:
            ui.tell(window if shiboken6.isValid(window) else None, "Church year", reason)

    def set_banner_channels(self, on):
        ids = [d["id"] for d in self.store.destinations if d["kind"] == "youtube"]
        self.church["banner_channels"] = ids if on else []
        for box in self.channel_boxes.values():
            box.blockSignals(True)
            box.setChecked(on)
            box.blockSignals(False)
        self._save()
        self._show_boxes()

    def _box_ticked(self):
        ticked = [i for i, b in self.channel_boxes.items() if b.isChecked()]
        self.church["banner_channels"] = ticked
        if not ticked:
            self.banner_switch.blockSignals(True)
            self.banner_switch.setChecked(False)
            self.banner_switch.blockSignals(False)
        self._save()
        self._show_boxes()

    def _show_boxes(self):
        for b in self.channel_boxes.values():
            b.setVisible(self.banner_switch.isChecked() and len(self.channel_boxes) > 1)

    # ---- drawing --------------------------------------------------------------------------

    def table_shown(self):
        return self.grid_host is not None and not self.grid_host.isHidden()

    def rebuild(self):
        ui.clear(self.lower)
        tradition = self.church.get("tradition") or ""
        youtube = [d for d in self.store.destinations if d["kind"] == "youtube"]
        self.banner_switch = ui.Switch(bool(set(self.church.get("banner_channels") or []) & {d["id"] for d in youtube}))
        self.banner_switch.setEnabled(bool(youtube))
        self.banner_hint = ui.label("Connect a YouTube channel first." if not youtube else
                                    "Uses the banner pictures below. Switched off, the channel's own banner is put back.",
                                    "small", wrap=True)
        self.banner_switch.toggled.connect(self.set_banner_channels)
        row = QHBoxLayout()
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(ui.label("Change the channel banner when the season changes", "strong"))
        words.addWidget(self.banner_hint)
        row.addLayout(words, 1)
        row.addWidget(self.banner_switch, 0, Qt.AlignVCenter)
        self.lower.addLayout(row)
        self.channel_boxes = {}
        chosen = set(self.church.get("banner_channels") or [])
        for d in youtube:
            tick = QCheckBox(d["name"])
            tick.setChecked(d["id"] in chosen)
            tick.toggled.connect(lambda _=False: self._box_ticked())
            self.channel_boxes[d["id"]] = tick
            self.lower.addWidget(tick)
        self._show_boxes()
        self.grid_host = None
        self.sentence = ui.label(PICK_NOTHING, "sub", wrap=True)
        self.year = ui.label("", "small", wrap=True)
        if not tradition:
            self.lower.addWidget(ui.rule())
            self.lower.addWidget(self.sentence)
            self.year.hide()
            return
        self.sentence.hide()
        self.lower.addWidget(ui.rule())
        self.grid_host = QWidget()
        grid = QGridLayout(self.grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(0, 1)
        for col, text in enumerate(["Season / day", "Stream thumbnail", "Channel banner"]):
            grid.addWidget(ui.label(text.upper(), "caps"), 0, col)
        r = 1
        r = self._row(grid, r, EVERYDAY, "Everyday", False, False)
        seasons, _ = self._structure()
        for season in seasons:
            opened = season["id"] in self.open
            r = self._row(grid, r, season["id"], season["name"], bool(season["feasts"]), opened)
            if opened:
                for feast in season["feasts"]:
                    r = self._row(grid, r, feast["id"], feast["name"], False, False, indent=True)
        self.lower.addWidget(self.grid_host)
        self.lower.addWidget(ui.label(THUMBNAIL_HINT, "small", wrap=True))
        self.lower.addWidget(ui.label(BANNER_HINT, "small", wrap=True))
        self.lower.addWidget(self.year)
        self.year.setText(self._this_year())
        self.year.show()

    def _row(self, grid, r, slot, name, foldable, opened, indent=False):
        head = QHBoxLayout()
        head.setContentsMargins(22 if indent else 0, 0, 0, 0)
        head.setSpacing(4)
        if foldable:
            fold = ui.button("▾" if opened else "▸", "var", lambda _=False, s=slot: self._fold(s),
                             "Show or hide this season's feast days")
            fold.setFixedWidth(28)
            head.addWidget(fold)
        elif not indent:
            head.addSpacing(30)
        head.addWidget(ui.label(name, "strong" if not indent else ""), 1)
        host = QWidget()
        host.setLayout(head)
        grid.addWidget(host, r, 0)
        grid.addWidget(self._cell(slot, "thumbnail"), r, 1)
        grid.addWidget(self._cell(slot, "banner"), r, 2)
        return r + 1

    def _fold(self, season):
        self.open ^= {season}
        self.rebuild()

    def _cell(self, slot, kind):
        cell = QWidget()
        cell.setMinimumWidth(CELL_WIDTH)
        _, parent = self._structure()
        if slot in parent and kind == "banner":
            return cell   # a feast day has no banner of its own
        text = self.cell_text(slot, kind)
        if slot == EVERYDAY and kind == "thumbnail":
            row = QHBoxLayout(cell)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(ui.label(text, "sub"))
            return cell
        name = self._file(slot, kind)
        shown = bool(name) and pictures.exists(name)
        row = QHBoxLayout(cell) if shown else QVBoxLayout(cell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6 if shown else 3)
        if shown:
            preview = ui.label("")
            preview.setFixedSize(*PREVIEW)
            preview.setPixmap(QPixmap(pictures.path(name)).scaled(
                *PREVIEW, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            preview.setToolTip(name)
            row.addWidget(preview)
        else:
            row.addWidget(ui.label(text, "warn" if name else "small", wrap=True))
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        buttons.addWidget(ui.button("Change…" if name else "Choose…", "mini",
                                    lambda _=False: self.pick(slot, kind)))
        if name:
            buttons.addWidget(ui.button("✕", "mini", lambda _=False: self.clear(slot, kind), "Remove this picture"))
        buttons.addStretch(1)
        row.addLayout(buttons)
        if shown:
            row.addStretch(1)
        return cell

    def _this_year(self):
        today = date.today()
        found = churchyear.seasons(self.church.get("tradition") or "", today, today + timedelta(days=365),
                                   self.church.get("orthodox_calendar") or "new")
        def day(d):
            return f"{d:%b} {d.day}"
        return "This year: " + " · ".join(f"{name} {day(first)} – {day(last)}" for _, name, first, last in found)


class WelcomeDialog(wizards.Wizard):
    """Shown once, the first time the window opens: what the app does, which church calendar to follow,
    and what to do next. Closing it any way counts as seen."""

    def __init__(self, parent, store, open_youtube):
        super().__init__(parent, "Welcome", "upcoming")
        self.store, self.open_youtube = store, open_youtube
        church = store.settings["church_year"]
        self.picker = TraditionPicker(church.get("tradition") or "", church.get("orthodox_calendar") or "new")
        self.connect_button = ui.button("Connect a YouTube channel", "primary", self.connect)
        self.connect_button.setVisible(not self.has_youtube())
        self.connect_button.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)   # not stretched across
        self.add_step("Welcome", "Welcome to Stream Scheduler", [
            ui.rich("Stream Scheduler puts your weekly services on YouTube by itself, with the date in each "
                    "title, and keeps your website pointing at the next one. It can also give each stream the "
                    "picture of its church season or feast day.")])
        self.add_step("Your church's calendar", "Which church calendar do you follow?", [
            self.picker, ui.label("You can change this any time in Settings → Church year.", "small", wrap=True)])
        self.add_step("Next steps", "Next steps", [
            self.connect_button,
            ui.label("Add a picture for each season and feast day in Settings → Church year.", wrap=True)])
        self.ready()

    def has_youtube(self):
        return any(d["kind"] == "youtube" for d in self.store.destinations)

    def connect(self):
        self.open_youtube()
        self.connect_button.setVisible(not self.has_youtube())

    def finish(self):
        church = self.store.settings["church_year"]
        church["tradition"], church["orthodox_calendar"] = self.picker.value()
        self.store.settings["welcomed"] = True
        self.store.save()
        return ""

    def reject(self):
        self.store.settings["welcomed"] = True
        self.store.save()
        super().reject()
