"""The smaller windows: a schedule, the words of one single stream, a preview of what would be sent,
a YouTube channel's options, and the About box."""
import copy
import os
from datetime import datetime, timedelta

from PySide6.QtCore import QDate, Qt, QTime, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QScrollArea, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

import engine
import obs
import paths
import recurrence
import titles
import ui
import youtube
from store import new_id
from wizards import YouTubeOptions

KIND_NAMES = {"youtube": "YouTube", "facebook": "Facebook", "wix": "Website", "wordpress": "WordPress",
              "webhook": "Webhook", "banner": "Channel banner"}


def time_edit(text, clock):
    edit = QTimeEdit(QTime.fromString(text, "HH:mm"))
    edit.setDisplayFormat("HH:mm" if clock == "24" else "h:mm AP")
    edit.setFixedWidth(110)
    pad(edit)
    return edit


def pad(spin):
    """Room at the left of a time or number field's text (the style sheet cannot reach it)."""
    inner = spin.findChild(QLineEdit)
    if inner:
        inner.setTextMargins(8, 0, 0, 0)


def variable_row(target, church=False):
    """Buttons that put {date} and the others where the cursor is in `target`. `church` adds {season} and
    {feast}, for when a tradition is set."""
    tips = {"series": "The series' name, from the schedule", "note": "A note typed for one single stream (Edit, "
            "on the Upcoming page)", "number": "Which stream of the series it is: 2. Needs a first date.",
            "nth": "The same as a word: 2nd. Needs a first date.",
            "season": "The season of the church year, e.g. Advent",
            "feast": "The day's name, e.g. Third Sunday in Advent, or Good Friday"}
    both = QVBoxLayout()
    both.setSpacing(5)
    rows = [("Insert:", titles.VARIABLES), ("Series:", titles.MORE_VARIABLES)]
    if church:
        rows.append(("Church:", titles.CHURCH_VARIABLES))
    for lead, names in rows:
        row = QHBoxLayout()
        row.setSpacing(6)
        head = ui.label(lead, "small")
        head.setFixedWidth(44)
        row.addWidget(head)
        for name in names:
            row.addWidget(ui.button("{" + name + "}", "var", lambda _=False, n=name: (
                target.insert("{" + n + "}") if isinstance(target, QLineEdit) else target.insertPlainText("{" + n + "}"),
                target.setFocus()), tips.get(name, "")))
        row.addStretch(1)
        both.addLayout(row)
    return both


class OptionalDate(QWidget):
    """A switch, a few words and a date: the date counts only while the switch is on."""

    def __init__(self, text, value, default):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.switch = ui.Switch(bool(value))
        self.date = QDateEdit(QDate.fromString(value, "yyyy-MM-dd") if value else default)
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("ddd, MMM d, yyyy")
        self.date.setMinimumWidth(170)
        self.date.setEnabled(bool(value))
        pad(self.date)
        self.switch.toggled.connect(self.date.setEnabled)
        row.addWidget(self.switch)
        row.addWidget(ui.label(text))
        row.addWidget(self.date)
        row.addStretch(1)

    def value(self):
        return self.date.date().toString("yyyy-MM-dd") if self.switch.isChecked() else ""


class ThumbnailPicker(QWidget):
    """Choose a picture file for the thumbnail, or none. `path` is the choice ("" for none)."""

    changed = Signal()

    def __init__(self, path, none_text="None: YouTube's own picture"):
        super().__init__()
        self.path, self.none_text = path or "", none_text
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.name = ui.label("", "sub")
        self.clear_button = ui.button("Remove", "mini", lambda: self.set(""))
        row.addWidget(ui.button("Choose a picture ...", "mini", self.choose,
                                "JPG or PNG, at most 2 MB. YouTube suggests 1280 × 720."))
        row.addWidget(self.clear_button)
        row.addWidget(self.name, 1)
        self.set(self.path)

    def set(self, path):
        self.path = path
        problem = youtube.thumbnail_problem(path) if path else ""
        self.name.setObjectName("error" if problem else "sub")
        ui.set_prop(self.name, "x", 1)
        self.name.setText(problem or os.path.basename(path) or self.none_text)
        self.name.setToolTip(path)
        self.clear_button.setVisible(bool(path))
        self.changed.emit()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Thumbnail", os.path.dirname(self.path),
                                              "Pictures (*.jpg *.jpeg *.png)")
        if path:
            self.set(path)


def bottom_bar(dialog, ok_text, on_ok):
    bar = QHBoxLayout()
    dialog.error = ui.label("", "error", wrap=True)
    bar.addWidget(dialog.error, 1)
    bar.addWidget(ui.button("Cancel", clicked=dialog.reject))
    bar.addWidget(ui.button(ok_text, "primary", on_ok))
    return bar


class ScheduleDialog(QDialog):
    """Make or change a schedule. After accept(), `schedule` is the result (not yet saved). With `copy_of`, a
    new schedule starts as a copy of that one (a new id, its own streams, none of the original's one-date
    changes), to be saved only if the user saves it."""

    def __init__(self, parent, store, schedule=None, copy_of=None):
        super().__init__(parent)
        self.store = store
        self.clock = store.settings.get("clock", "12")
        if copy_of:
            schedule = None
            copied = copy.deepcopy(copy_of)
            copied.update(id=new_id(), name=f"{copy_of.get('name', '')} (copy)".strip(), overrides={})
        self.schedule = dict(schedule) if schedule else copied if copy_of else {
            "id": new_id(), "name": "", "enabled": True, "weekdays": [6], "time": "08:00", "lead_days": 1,
            "create_time": "09:00", "title": "Sunday Service - {date}", "description": "", "date_format": "long",
            "destinations": [d["id"] for d in store.destinations if d["kind"] in engine.ENABLED], "overrides": {}}
        s = self.schedule
        self.setWindowTitle("Edit schedule" if schedule else "Copy of schedule" if copy_of else "New schedule")
        self.resize(780, 760)
        col = QVBoxLayout(self)
        col.setContentsMargins(26, 22, 18, 18)
        col.setSpacing(10)
        col.addWidget(ui.label(self.windowTitle(), "pagetitle"))
        body = QWidget()
        body.setObjectName("scrollbody")
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 12, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        col.addWidget(scroll, 1)

        self.name = QLineEdit(s["name"])
        self.name.setPlaceholderText("For your own lists, e.g. Sunday Service")
        self.days = []
        days = QHBoxLayout()
        days.setSpacing(6)
        for i, day in enumerate(titles.WEEKDAYS):
            b = ui.button(day[:3], "pick")
            b.setCheckable(True)
            b.setChecked(i in s["weekdays"])
            days.addWidget(b)
            self.days.append(b)
        days.addStretch(1)
        days_box = QWidget()
        days_box.setLayout(days)
        days.setContentsMargins(0, 0, 0, 0)
        self.repeat = ui.Segments([("weekly", "Every week"), ("once", "One time")], "once" if s.get("once") else "weekly")
        self.date = QDateEdit(QDate.fromString(s["once"], "yyyy-MM-dd") if s.get("once")
                              else QDate.currentDate().addDays(7))
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dddd, MMMM d, yyyy")
        self.date.setMinimumWidth(250)
        pad(self.date)
        when_box = QVBoxLayout()
        when_box.setSpacing(8)
        when_box.addWidget(self.repeat, 0, Qt.AlignLeft)
        when_box.addWidget(days_box)
        when_box.addWidget(self.date, 0, Qt.AlignLeft)
        self.starts = OptionalDate("First stream on or after", s.get("starts", ""), QDate.currentDate())
        self.until = OptionalDate("Last stream on or before", s.get("until", ""), QDate.currentDate().addDays(42))
        for w in (self.starts, self.until):
            w.setToolTip("For a series with a beginning and an end, such as Lent. Off: no limit.")
            when_box.addWidget(w)
            w.switch.toggled.connect(lambda *_: self.update_preview())
            w.date.dateChanged.connect(lambda *_: self.update_preview())

        def show_kind(*_):
            once = self.repeat.buttons["once"].isChecked()
            if getattr(self, "church_auto", False) and self.church.isEnabled():
                self.church.setChecked(not once)   # until the user chooses: weekly follows, one-time does not
            days_box.setVisible(not once)
            self.starts.setVisible(not once)
            self.until.setVisible(not once)
            self.date.setVisible(once)
            self.update_preview()
        self.repeat.changed.connect(show_kind)
        self.date.dateChanged.connect(lambda *_: self.update_preview())
        self.show_kind = show_kind
        self.time = time_edit(s["time"], self.clock)
        self.lead = QSpinBox()
        self.lead.setRange(1, recurrence.MAX_LEAD_DAYS)
        self.lead.setValue(int(s["lead_days"]))
        self.lead.setFixedWidth(56)
        pad(self.lead)
        self.create_time = time_edit(s["create_time"], self.clock)
        made = QHBoxLayout()
        made.setSpacing(8)
        for w in (self.lead, ui.label("day(s) before, at"), self.create_time):
            made.addWidget(w)
        made.addStretch(1)
        self.title = QLineEdit(s["title"])
        self.series = QLineEdit(s.get("series", ""))
        self.series.setPlaceholderText("Optional, e.g. Lent 2027. Written where the title or description says {series}.")
        self.thumbnail = ThumbnailPicker(s.get("thumbnail", ""))
        self.privacy = QComboBox()
        for key, text in (("", "As the channel is set"), ("public", "Public: everyone"),
                          ("unlisted", "Unlisted: only with the link"), ("private", "Private: only you")):
            self.privacy.addItem(text, key)
        self.privacy.setCurrentIndex(max(0, self.privacy.findData(s.get("privacy", ""))))
        self.playlist = QLineEdit(s.get("playlist", ""))
        self.playlist.setPlaceholderText("Optional: paste a playlist's link. Empty: as the channel is set.")
        # starting and ending with OBS: the schedule's own choice, or else the channel's as it is now
        channel = next((d for d in (store.destination(i) for i in s["destinations"]) if d and d["kind"] == "youtube"),
                       next((d for d in store.destinations if d["kind"] == "youtube"), None))
        self.channel_auto = engine.youtube_auto(channel.get("options", {}) if channel else {})
        self.auto_start = ui.Switch(bool(s["auto_start"]) if s.get("auto_start") is not None else self.channel_auto[0])
        self.auto_stop = ui.Switch(bool(s["auto_stop"]) if s.get("auto_stop") is not None else self.channel_auto[1])
        tube = QVBoxLayout()
        tube.setSpacing(6)
        tube.addWidget(self.privacy, 0, Qt.AlignLeft)
        tube.addWidget(self.playlist)
        tube.addWidget(ui.toggle_row(self.auto_start, "Start automatically when OBS connects"))
        tube.addWidget(ui.toggle_row(self.auto_stop, "End automatically when OBS stops"))
        tube.addWidget(ui.label("Unless you change them here, these follow the channel's Options on the "
                                "Destinations page.", "small", wrap=True))
        has_tradition = bool(self.tradition())
        # A new schedule follows the church year when it repeats weekly. A one-time one (a Thanksgiving Eve
        # service, say) uses its own thumbnail unless the user switches this on. A choice made here is kept.
        self.church_auto = not schedule and not copy_of
        self.church = ui.Switch(has_tradition and (s["follow_church_year"] if "follow_church_year" in s
                                                   else self.church_auto and not s.get("once")))
        self.church.setEnabled(has_tradition)
        self.church.clicked.connect(self.church_chosen)
        self.church_line = ui.label(
            "Uses the picture of the season or feast day of each service, from Settings \u2192 Church year. "
            "This schedule's thumbnail is used when there is none." if has_tradition
            else "Choose your church's calendar in Settings first.", "small", wrap=True)
        church_box = QVBoxLayout()
        church_box.setSpacing(5)
        church_box.addWidget(ui.toggle_row(self.church, "Follow the church year"))
        church_box.addWidget(self.church_line)
        self.date_format = QComboBox()
        sample = datetime(2027, 11, 15)
        for key in titles.DATE_FORMATS:
            self.date_format.addItem(titles.format_date(sample, key), key)
        self.date_format.setCurrentIndex(max(0, self.date_format.findData(s["date_format"])))
        self.description = QPlainTextEdit(s["description"])
        self.description.setPlaceholderText("Shown under the video. The same {names} work here.")
        self.description.setFixedHeight(84)
        self.dests = {}
        dest_row = QHBoxLayout()
        dest_row.setSpacing(6)
        for d in store.destinations:
            if d["kind"] not in engine.ENABLED:
                continue
            b = ui.button(f"{KIND_NAMES[d['kind']]} · {d['name']}", "pick")
            b.setCheckable(True)
            b.setChecked(d["id"] in s["destinations"])
            dest_row.addWidget(b)
            self.dests[d["id"]] = b
        if not self.dests:
            dest_row.addWidget(ui.label("None connected yet. You can save the schedule and add them on the "
                                        "Destinations page.", "sub", wrap=True), 1)
        else:
            dest_row.addStretch(1)

        self.encoder = QComboBox()
        self.encoder.addItem("Don't check OBS", "")
        for e in store.encoders:
            self.encoder.addItem(e["name"], e["id"])
        self.encoder.setCurrentIndex(max(0, self.encoder.findData(s.get("encoder_id", ""))))
        rounds = (engine.obs_rounds(s) + [0])[:2] if s.get("obs_checks") else list(engine.OBS_CHECKS)
        self.obs_first, self.obs_second = QSpinBox(), QSpinBox()
        for spin, value in ((self.obs_first, rounds[0]), (self.obs_second, rounds[1])):
            spin.setRange(0, 600)
            spin.setValue(value)
            spin.setFixedWidth(64)
            pad(spin)
        self.obs_second.setSpecialValueText("off")
        self.obs_first.setRange(1, 600)
        obs_box = QVBoxLayout()
        obs_box.setSpacing(6)
        obs_box.addWidget(self.encoder, 0, Qt.AlignLeft)
        self.obs_when = QWidget()
        when_row = QHBoxLayout(self.obs_when)
        when_row.setContentsMargins(0, 0, 0, 0)
        when_row.setSpacing(8)
        for w in (ui.label("Check"), self.obs_first, ui.label("and"), self.obs_second,
                  ui.label("minutes before the start")):
            when_row.addWidget(w)
        when_row.addStretch(1)
        obs_box.addWidget(self.obs_when)
        self.obs_open = QSpinBox()
        self.obs_open.setRange(0, 600)
        self.obs_open.setSpecialValueText("don't")
        self.obs_open.setValue(engine.obs_open_minutes(s))
        self.obs_open.setFixedWidth(72)
        pad(self.obs_open)
        self.obs_profile, self.obs_collection = QComboBox(), QComboBox()
        for combo, value, empty in ((self.obs_profile, s.get("obs_profile", ""), "Unchanged"),
                                    (self.obs_collection, s.get("obs_collection", ""), "Unchanged")):
            combo.setEditable(True)
            combo.addItem("")
            if value:
                combo.addItem(value)
            combo.setCurrentText(value)
            combo.lineEdit().setPlaceholderText(empty)
            combo.setMinimumWidth(130)
            combo.setMaximumWidth(170)
        self.obs_read = ui.button("Read from OBS", "mini", self.read_obs,
                                  "Fill the lists with the profiles and scene collections of this OBS (it must be open)")
        self.obs_open_box = QWidget()
        open_col = QVBoxLayout(self.obs_open_box)
        open_col.setContentsMargins(0, 0, 0, 0)
        open_col.setSpacing(6)
        open_row = QHBoxLayout()
        open_row.setSpacing(8)
        for w in (ui.label("Open OBS"), self.obs_open, ui.label("minutes before the start, if it is not open")):
            open_row.addWidget(w)
        open_row.addStretch(1)
        pick_row = QHBoxLayout()
        pick_row.setSpacing(8)
        for w in (ui.label("Profile"), self.obs_profile, ui.label("Scene collection"), self.obs_collection,
                  self.obs_read):
            pick_row.addWidget(w)
        pick_row.addStretch(1)
        open_col.addLayout(open_row)
        open_col.addLayout(pick_row)
        obs_box.addWidget(self.obs_open_box)
        self.obs_remote_note = ui.label("OBS on another computer cannot be opened from here: if it is closed, "
                                        "the check tells you.", "small", wrap=True)
        obs_box.addWidget(self.obs_remote_note)
        self.obs_open.valueChanged.connect(lambda *_: self.show_obs())
        obs_box.addWidget(ui.label("Is OBS open, and set to the stream key of this schedule's YouTube stream? You "
                                   "are told on the Alerts page's channels if not. The app never changes OBS."
                                   if store.encoders else "To check OBS before each stream, add OBS on the "
                                   "Destinations page.", "small", wrap=True))
        self.encoder.currentIndexChanged.connect(lambda *_: self.show_obs())
        self.encoder.setEnabled(bool(store.encoders))
        self.show_obs()

        title_box = QVBoxLayout()
        title_box.setSpacing(5)
        title_box.addWidget(self.title)
        title_box.addLayout(variable_row(self.title, bool(self.tradition())))
        rows = [("Name", self.name), ("Repeats", when_box), ("Stream time", self.time),
                ("Create it", made), ("Title", title_box), ("Date written as", self.date_format),
                ("Series", self.series), ("Description", self.description), ("Thumbnail", self.thumbnail),
                ("Church year", church_box), ("On YouTube", tube), ("Send to", dest_row), ("OBS", obs_box)]
        for i, (text, thing) in enumerate(rows):
            grid.addWidget(ui.label(text, "strong"), i, 0, Qt.AlignTop)
            if isinstance(thing, QWidget):
                grid.addWidget(thing, i, 1, Qt.AlignLeft if thing in (self.time, self.date_format) else Qt.Alignment())
            else:
                grid.addLayout(thing, i, 1)

        preview = ui.card()
        box = QVBoxLayout(preview)
        box.setContentsMargins(16, 12, 16, 12)
        box.setSpacing(3)
        box.addWidget(ui.label("PREVIEW OF THE NEXT STREAM", "caps"))
        self.preview_title = ui.label("", "big", wrap=True)
        self.preview_when = ui.label("", "sub", wrap=True)
        box.addWidget(self.preview_title)
        box.addWidget(self.preview_when)
        col.addWidget(preview)
        bar = bottom_bar(self, "Save", self.save)
        bar.insertWidget(0, ui.button("Preview what is sent", clicked=self.show_preview,
                                      tip="Everything the platforms would be told for the next streams. "
                                          "Nothing is sent."))
        col.addLayout(bar)

        for b in self.days:
            b.toggled.connect(self.update_preview)
        for signal in (self.title.textChanged, self.time.timeChanged, self.create_time.timeChanged,
                       self.lead.valueChanged, self.date_format.currentIndexChanged, self.series.textChanged):
            signal.connect(self.update_preview)
        self.show_kind()

    def tradition(self):
        return (self.store.settings.get("church_year") or {}).get("tradition", "")

    def church_chosen(self, *_):
        """The user flipped "Follow the church year": from now on the kind of schedule no longer changes it."""
        self.church_auto = False

    def value(self):
        s = dict(self.schedule)
        s.update(name=self.name.text().strip(), weekdays=[i for i, b in enumerate(self.days) if b.isChecked()],
                 time=self.time.time().toString("HH:mm"), lead_days=self.lead.value(),
                 create_time=self.create_time.time().toString("HH:mm"), title=self.title.text().strip(),
                 date_format=self.date_format.currentData(), description=self.description.toPlainText().strip(),
                 destinations=[i for i, b in self.dests.items() if b.isChecked()],
                 series=self.series.text().strip(), thumbnail=self.thumbnail.path,
                 privacy=self.privacy.currentData(), playlist=self.playlist.text().strip(),
                 starts=self.starts.value(), until=self.until.value())
        if self.tradition():   # with none set, the stored choice is left as it was
            s["follow_church_year"] = self.church.isChecked()
        elif "follow_church_year" not in s:
            s["follow_church_year"] = False
        s.pop("once", None)
        for key in ("encoder_id", "obs_checks", "obs_open", "obs_profile", "obs_collection"):
            s.pop(key, None)
        # kept only when the schedule had its own choice, or one is made here: otherwise the channel's follows
        for key, switch, inherited in (("auto_start", self.auto_start, self.channel_auto[0]),
                                       ("auto_stop", self.auto_stop, self.channel_auto[1])):
            if self.schedule.get(key) is not None or switch.isChecked() != inherited:
                s[key] = switch.isChecked()
            else:
                s.pop(key, None)
        if self.encoder.currentData():
            s["encoder_id"] = self.encoder.currentData()
            s["obs_checks"] = [m for m in (self.obs_first.value(), self.obs_second.value()) if m]
            if self.chosen_encoder().get("local"):
                s["obs_open"] = self.obs_open.value()
                s["obs_profile"] = self.obs_profile.currentText().strip() if self.obs_open.value() else ""
                s["obs_collection"] = self.obs_collection.currentText().strip() if self.obs_open.value() else ""
        if self.repeat.buttons["once"].isChecked():
            s["once"] = self.date.date().toString("yyyy-MM-dd")
            s.update(starts="", until="")
        return s

    def chosen_encoder(self):
        return self.store.encoder(self.encoder.currentData() or "")

    def show_obs(self):
        encoder = self.chosen_encoder()
        local = bool(encoder and encoder.get("local"))
        self.obs_when.setVisible(bool(encoder))
        self.obs_open_box.setVisible(local)
        self.obs_remote_note.setVisible(bool(encoder) and not local)
        for w in (self.obs_profile, self.obs_collection, self.obs_read):
            w.setEnabled(self.obs_open.value() > 0)

    def read_obs(self):
        encoder = self.chosen_encoder()
        if not encoder:
            return
        vault = self.parent().vault if hasattr(self.parent(), "vault") else None
        self.obs_read.setEnabled(False)
        self.obs_read.setText("Reading ...")

        def done(found, error):
            self.obs_read.setEnabled(True)
            self.obs_read.setText("Read from OBS")
            if error:
                ui.tell(self, "Read from OBS", str(error))
                return
            for combo, names in ((self.obs_profile, found["profiles"]), (self.obs_collection, found["collections"])):
                keep = combo.currentText()
                combo.clear()
                combo.addItems([""] + names)
                combo.setCurrentText(keep)
        ui.run_async(lambda: obs.info(encoder["host"], encoder["port"],
                                      engine.encoder_password(vault, encoder) if vault else ""), done)

    def show_preview(self):
        PreviewDialog(self, self.store, self.value()).exec()

    def update_preview(self, *_):
        s = self.value()
        now = datetime.now()
        coming = recurrence.occurrences(s, now, now + timedelta(days=366)) if s["weekdays"] or s.get("once") else []
        if not coming:
            self.preview_title.setText("That date and time have passed" if s.get("once")
                                       else "No stream is left between the first and the last date"
                                       if s["weekdays"] else "Choose at least one stream day")
            self.preview_when.setText("")
            return
        when = coming[0]
        made = recurrence.create_at(s, when)
        self.preview_title.setText(engine.text_for(self.store, s, when)[0] or "(no title)")
        self.preview_when.setText(
            f"Goes live {titles.format_date(when, 'weekday')} at {titles.format_time(when, self.clock)}  ·  "
            f"created on {titles.format_date(made, 'weekday')} at {titles.format_time(made, self.clock)}")

    def save(self):
        s = self.value()
        now = datetime.now()
        sample = titles.render(s["title"], now.replace(month=9, day=30), "weekday")  # about the longest date
        found = titles.problems(sample, s["description"])
        if not s["name"]:
            found.insert(0, "Give the schedule a name.")
        if not s["weekdays"] and not s.get("once"):
            found.insert(0, "Choose at least one stream day.")
        if s.get("once") and not recurrence.occurrences(s, now, now):
            found.insert(0, "That date and time have passed. Choose a later one.")
        if s.get("starts") and s.get("until") and s["until"] < s["starts"]:
            found.insert(0, "The last date is before the first date.")
        if s.get("playlist") and not youtube.playlist_id(s["playlist"]):
            found.append("The playlist is not understood. Paste the playlist's link from YouTube, or leave it empty.")
        if s.get("thumbnail") and youtube.thumbnail_problem(s["thumbnail"]):
            found.append(youtube.thumbnail_problem(s["thumbnail"]))
        if found:
            self.error.setText(found[0])
            return
        self.schedule = s
        self.accept()


class OverrideDialog(QDialog):
    """Other words, or another time, for one single stream. After accept(), `result` is the override:
    {} to go back to the schedule's own, or some of {"title", "description", "time"}."""

    def __init__(self, parent, store, item):
        super().__init__(parent)
        self.item = item
        self.store = store
        schedule = item["schedule"]
        self.has_tradition = (store.settings.get("church_year") or {}).get("tradition", "")
        over = schedule.get("overrides", {}).get(item["date"], {})
        self.result = dict(over)
        self.setWindowTitle("Edit this stream")
        self.resize(660, 640)
        self.clock = store.settings.get("clock", "12")
        self.exists = any(e and e["status"] == "created" for _, e in item["targets"])
        col = QVBoxLayout(self)
        col.setContentsMargins(26, 22, 26, 18)
        col.setSpacing(10)
        col.addWidget(ui.label("Edit this stream only", "pagetitle"))
        col.addWidget(ui.label(
            f"{schedule['name']} · {titles.format_date(item['when'], 'weekday')}. The other streams of the "
            "schedule keep the schedule's own title, description and time."
            + (" This stream already exists: saving changes it on YouTube and on the website."
               if self.exists else ""), "sub", wrap=True))
        self.time = time_edit(over.get("time") or schedule["time"], self.clock)
        time_row = QHBoxLayout()
        time_row.addWidget(ui.label("Starts at", "strong"))
        time_row.addWidget(self.time)
        time_row.addStretch(1)
        col.addLayout(time_row)
        self.title = QLineEdit(over.get("title") or schedule.get("title", ""))
        self.description = QPlainTextEdit(over["description"] if "description" in over
                                          else schedule.get("description", ""))
        col.addWidget(ui.label("Title", "strong"))
        col.addWidget(self.title)
        col.addLayout(variable_row(self.title, bool(self.has_tradition)))
        col.addWidget(ui.label("Description", "strong"))
        col.addWidget(self.description, 1)
        self.note = QLineEdit(over.get("note", ""))
        self.note.setPlaceholderText("Optional, e.g. with baptism. Written where the title or description says {note}.")
        col.addWidget(ui.label("Note for this date", "strong"))
        col.addWidget(self.note)
        self.thumbnail = ThumbnailPicker(over.get("thumbnail", ""), "The schedule's own")
        col.addWidget(ui.label("Thumbnail for this stream", "strong"))
        col.addWidget(self.thumbnail)
        self.church = ui.Switch(engine.follows_church_year(schedule, item["date"]))
        self.church_line = ui.label("", "small", wrap=True)
        self.church_box = QWidget()
        church_col = QVBoxLayout(self.church_box)
        church_col.setContentsMargins(0, 0, 0, 0)
        church_col.setSpacing(5)
        church_col.addWidget(ui.toggle_row(self.church, "Follow the church year for this stream"))
        church_col.addWidget(self.church_line)
        self.church_box.setVisible(bool(self.has_tradition))
        col.addWidget(self.church_box)
        self.church.toggled.connect(self.show_church)
        self.time.timeChanged.connect(self.show_church)
        self.thumbnail.changed.connect(self.show_church)
        self.show_church()
        bar = bottom_bar(self, "Save for this stream", self.save)
        if any(over.get(k) for k in ("title", "time", "note", "thumbnail")) or "description" in over \
                or "church_year" in over:
            bar.insertWidget(0, ui.button("Use the schedule's own again", clicked=self.reset))
        col.addLayout(bar)

    def show_church(self, *_):
        """Say what picture this stream would get with the switch as it is now."""
        if not self.has_tradition:
            return
        schedule = self.item["schedule"]
        key = self.item["date"]
        over = dict(schedule.get("overrides", {}).get(key, {}), church_year=self.church.isChecked())
        if self.thumbnail.path:
            over["thumbnail"] = self.thumbnail.path
        else:
            over.pop("thumbnail", None)
        trial = dict(schedule, overrides=dict(schedule.get("overrides", {}), **{key: over}))
        when = datetime.combine(self.item["when"].date(), recurrence.parse_time(self.time.time().toString("HH:mm")))
        picture = engine.picture_for(self.store, trial, when)
        day = picture["day"]
        self.church_line.setText(f"{day['name'] or day['season_name']} \u00b7 {picture['why']}" if day
                                 else picture["why"])

    def reset(self):
        self.result = {k: v for k, v in self.result.items() if k == "skip"}
        self.accept()

    def save(self):
        title, description = self.title.text().strip(), self.description.toPlainText().strip()
        found = titles.problems(titles.render(title, self.item["when"]), description)
        if self.thumbnail.path and youtube.thumbnail_problem(self.thumbnail.path):
            found.append(youtube.thumbnail_problem(self.thumbnail.path))
        if found:
            self.error.setText(found[0])
            return
        schedule = self.item["schedule"]
        at = self.time.time().toString("HH:mm")
        when = datetime.combine(self.item["when"].date(), recurrence.parse_time(at))
        if when - datetime.now() < engine.MIN_AHEAD:
            self.error.setText("That time is less than 12 minutes away, or has passed.")
            return
        keep = ("skip",) if self.has_tradition else ("skip", "church_year")   # no tradition: leave it as it was
        self.result = {k: v for k, v in self.result.items() if k in keep}
        if (title, description) != (schedule.get("title", ""), schedule.get("description", "")):
            self.result.update(title=title, description=description)
        if at != schedule["time"]:
            self.result["time"] = at
        if self.has_tradition and self.church.isChecked() != bool(schedule.get("follow_church_year", False)):
            self.result["church_year"] = self.church.isChecked()
        if self.note.text().strip():
            self.result["note"] = self.note.text().strip()
        if self.thumbnail.path:
            self.result["thumbnail"] = self.thumbnail.path
        self.accept()


class PreviewDialog(QDialog):
    """What a schedule would send for its next streams. Nothing is sent."""

    def __init__(self, parent, store, schedule):
        super().__init__(parent)
        self.setWindowTitle("Preview")
        self.resize(700, 680)
        clock = store.settings.get("clock", "12")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 22, 18, 18)
        outer.setSpacing(10)
        outer.addWidget(ui.label("What would be sent", "pagetitle"))
        outer.addWidget(ui.label("Nothing is sent now. These are the next streams of this schedule as the "
                                 "platforms would be told, with what you have filled in so far.", "sub", wrap=True))
        body = QWidget()
        body.setObjectName("scrollbody")
        col = QVBoxLayout(body)
        col.setContentsMargins(0, 0, 12, 0)
        col.setSpacing(12)
        streams = engine.preview(store, schedule, 3) if schedule.get("weekdays") or schedule.get("once") else []
        if not streams:
            col.addWidget(ui.label("This schedule has no coming stream: choose its days and dates first.", "sub",
                                   wrap=True))
        for stream in streams:
            card = ui.card()
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 12, 16, 14)
            box.setSpacing(5)
            box.addWidget(ui.label(titles.format_date(stream["when"], "weekday").upper() + "  ·  "
                                   + titles.format_time(stream["when"], clock), "caps"))
            box.addWidget(ui.label(stream["title"] or "(no title)", "big", wrap=True))
            box.addWidget(ui.label(f"{len(stream['title'])} of {titles.TITLE_LIMIT} characters  ·  created "
                                   f"{titles.short_day(stream['create_at'], clock)}", "small"))
            for problem in stream["problems"]:
                box.addWidget(ui.label("✗  " + problem, "error", wrap=True))
            words = ui.label(stream["description"] or "(no description)", "sub", wrap=True)
            words.setTextFormat(Qt.PlainText)
            box.addWidget(words)
            if not stream["destinations"]:
                box.addWidget(ui.label("No destination is chosen: nothing would be created.", "error", wrap=True))
            for dest in stream["destinations"]:
                box.addSpacing(4)
                box.addWidget(ui.rule())
                box.addWidget(ui.label(f"{KIND_NAMES[dest['kind']]} · {dest['name']}", "strong"))
                if dest["kind"] == "youtube" and stream.get("picture"):
                    pixmap = QPixmap(stream["picture"])
                    if not pixmap.isNull():
                        shown = QLabel()
                        shown.setPixmap(pixmap.scaled(160, 90, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                        box.addWidget(shown, 0, Qt.AlignLeft)
                lines = QGridLayout()
                lines.setHorizontalSpacing(14)
                lines.setVerticalSpacing(3)
                lines.setColumnStretch(1, 1)
                for i, (name, value) in enumerate(dest["lines"]):
                    lines.addWidget(ui.label(name, "small"), i, 0, Qt.AlignTop)
                    lines.addWidget(ui.label(str(value), wrap=True), i, 1)
                box.addLayout(lines)
            col.addWidget(card)
        col.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        bar = QHBoxLayout()
        bar.addStretch(1)
        bar.addWidget(ui.button("Close", "primary", self.accept))
        outer.addLayout(bar)


class YouTubeOptionsDialog(QDialog):
    def __init__(self, parent, dest):
        super().__init__(parent)
        self.setWindowTitle("YouTube options")
        self.resize(680, 760)
        col = QVBoxLayout(self)
        col.setContentsMargins(26, 22, 26, 18)
        col.setSpacing(12)
        col.addWidget(ui.label(dest["name"], "pagetitle"))
        col.addWidget(ui.label("Used for every stream this app creates on the channel.", "sub"))
        self.options = YouTubeOptions(dest.get("options", {}))
        col.addWidget(self.options)
        col.addStretch(1)
        col.addLayout(bottom_bar(self, "Save", self.save))

    def save(self):
        problem = self.options.problem()
        if problem:
            self.error.setText(problem)
        else:
            self.accept()


class AboutDialog(QDialog):
    """Who made the app, who publishes it, which version this is, and its license."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(f"About {paths.APP_NAME}")
        self.setMinimumWidth(460)
        col = QVBoxLayout(self)
        col.setContentsMargins(26, 22, 26, 18)
        col.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(ui.Logo(48))
        names = QVBoxLayout()
        names.setSpacing(2)
        names.addWidget(ui.label(paths.APP_NAME, "pagetitle"))
        names.addWidget(ui.label(f"Version {paths.VERSION}", "sub"))
        head.addLayout(names, 1)
        col.addLayout(head)
        col.addWidget(ui.rule())
        facts = QGridLayout()
        facts.setHorizontalSpacing(18)
        facts.setVerticalSpacing(8)
        facts.setColumnStretch(1, 1)
        for row, (name, html) in enumerate([
                ("Author", paths.AUTHOR),
                ("Publisher", f"<a href='{paths.PUBLISHER_URL}'>{paths.PUBLISHER}</a>"),
                ("Version", paths.VERSION),
                ("License", f"<a href='{paths.LICENSE_URL}'>MIT License</a>"),
                ("Project", f"<a href='{paths.PROJECT_URL}'>{paths.PROJECT_URL.split('//')[1]}</a>")]):
            facts.addWidget(ui.label(name, "sub"), row, 0, Qt.AlignTop)
            facts.addWidget(ui.rich(html), row, 1)
        col.addLayout(facts)
        col.addWidget(ui.rule())
        col.addWidget(ui.label(
            f"{paths.COPYRIGHT}. Free software: anyone may use, copy, change and share it, as long as the "
            "copyright notice and license are kept with it. It comes without warranty of any kind.", "small", wrap=True))
        col.addWidget(ui.label(
            "YouTube and Facebook are trademarks of their owners; this app is not affiliated with or endorsed by "
            "Google, Meta or Wix.", "small", wrap=True))
        col.addWidget(ui.label(
            "The headings are set in Fraunces, by The Fraunces Project Authors, under the SIL Open Font License.",
            "small", wrap=True))
        bar = QHBoxLayout()
        bar.addStretch(1)
        bar.addWidget(ui.button("Close", "primary", self.accept))
        col.addLayout(bar)
