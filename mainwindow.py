"""The main window: a menu at the left and six pages (Upcoming, Schedules, Destinations, History, Alerts,
Settings).

While the window lives (also hidden in the tray) it asks engine.run_due() once a minute to create
the streams whose time has come, and then notify.after() to tell about what needs the user.
"""
import os
from datetime import datetime

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QMainWindow, QMenu, QScrollArea, QStackedWidget, QSystemTrayIcon,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import applog
import autostart
import churchui
import engine
import facebook
import net
import notify
import paths
import recurrence
import titles
import ui
import updates
import vault as vault_module
import winsetup
from dialogs import KIND_NAMES, AboutDialog, OverrideDialog, ScheduleDialog, YouTubeOptionsDialog, time_edit
from wizards import NOTIFY_WIZARDS, ObsWizard, UnattendedWizard, WebhookWizard, WixWizard, WordPressWizard, YouTubeWizard

CHECK_EVERY_MS = 60_000
WIZARDS = {"youtube": YouTubeWizard, "wix": WixWizard, "wordpress": WordPressWizard, "webhook": WebhookWizard}
DONE_WORDS = {"youtube": "Scheduled", "webhook": "Sent"}   # the others: "Updated"
short_day = titles.short_day


def church_tag(item):
    """The day in the church year of a coming stream, for its chip on Upcoming: the day's name (else its
    season's), and, when the stream follows the church year, which picture it gets. "" with no tradition."""
    day = item["church"]
    if not day:
        return ""
    tag = day["name"] or day["season_name"]
    if engine.follows_church_year(item["schedule"], item["date"]):
        tag += "  ·  " + item["picture_why"]
    return tag


class Page(QWidget):
    """A page: a title, a line under it, buttons at the right, and a scrolling column of cards."""

    def __init__(self, window, title, sub):
        super().__init__()
        self.window_, self.store, self.vault = window, window.store, window.vault
        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 26, 30, 0)
        outer.setSpacing(16)
        head = QHBoxLayout()
        words = QVBoxLayout()
        words.setSpacing(3)
        words.addWidget(ui.label(title, "pagetitle"))
        words.addWidget(ui.label(sub, "sub", wrap=True))
        head.addLayout(words, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        head.addLayout(self.actions)
        outer.addLayout(head)
        body = QWidget()
        body.setObjectName("scrollbody")
        self.col = QVBoxLayout(body)
        self.col.setContentsMargins(0, 0, 8, 24)
        self.col.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

    clock = property(lambda self: self.store.settings.get("clock", "12"))

    def refresh(self):
        ui.clear(self.col)
        self.fill()
        self.col.addStretch(1)

    def section(self, title, rows):
        self.col.addWidget(ui.label(title.upper(), "caps"))
        card = ui.card()
        box = QVBoxLayout(card)
        box.setContentsMargins(18, 6, 18, 6)
        box.setSpacing(0)
        for i, (name, hint, widget) in enumerate(rows):
            if i:
                box.addWidget(ui.rule())
            row = QHBoxLayout()
            row.setContentsMargins(0, 11, 0, 11)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(ui.label(name, "strong"))
            words.addWidget(ui.label(hint, "small", wrap=True))
            row.addLayout(words, 1)
            if widget:
                row.addWidget(widget, 0, Qt.AlignVCenter)
            box.addLayout(row)
        self.col.addWidget(card)

    def empty(self, heading, text, button=None):
        card = ui.card()
        box = QVBoxLayout(card)
        box.setContentsMargins(26, 30, 26, 30)
        box.setSpacing(8)
        box.addWidget(ui.label(heading, "heading"), 0, Qt.AlignHCenter)
        lab = ui.label(text, "sub", wrap=True)
        lab.setAlignment(Qt.AlignHCenter)
        box.addWidget(lab)
        if button:
            box.addSpacing(6)
            box.addWidget(button, 0, Qt.AlignHCenter)
        self.col.addWidget(card)


class UpcomingPage(Page):
    def __init__(self, window):
        super().__init__(window, "Upcoming streams",
                         "What your schedules will create next. Each stream is created by itself.")
        self.check_button = ui.button("Check now", clicked=window.check_all,
                                      tip="See that every scheduled stream is still on YouTube and on the website, "
                                          "put back what is missing, create what is due, and look at OBS for "
                                          "the streams of the next three hours")
        self.actions.addWidget(self.check_button)

    def fill(self):
        problem = self.vault.available()
        if problem:
            self.col.addWidget(ui.callout("No safe place for sign-ins", problem, "warn", "warn"))
        new = updates.available(self.store)
        if new:
            self.col.addWidget(ui.callout(
                f"Version {new['version']} is available",
                f"You have {paths.VERSION}. <a href='{new['url']}'>Open the download page</a> and install it over "
                "this one: your schedules, destinations and sign-ins are kept.", icon="upcoming"))
        for dest_id, why in notify.settings(self.store)["health"].items():
            dest = self.store.destination(dest_id)
            if dest:
                self.col.addWidget(ui.callout(f"The sign-in of “{dest['name']}” stopped working",
                                              f"{why} Until then, nothing can be scheduled there.", "warn", "warn"))
        if not self.store.destinations or not self.store.schedules:
            first = not self.store.destinations
            self.empty("Two steps to your first automatic stream" if first else "Now create a schedule",
                       "1. Connect your YouTube channel.   2. Create a schedule, for example every Sunday "
                       "at 8:00 AM.\nFrom then on the streams appear on YouTube by themselves."
                       if first else "Say when you stream and what the title is. The app does the rest.",
                       ui.button("Connect a destination" if first else "New schedule", "primary",
                                 lambda: self.window_.show_page(2 if first else 1)))
            return
        items = engine.upcoming(self.store, limit=10)
        if not items:
            self.empty("Nothing coming up", "Every schedule is switched off.")
        coming = next((item for item in items if not item["skipped"]), None)
        for item in items:
            card = self.stream_card(item, first=item is coming)
            self.col.addWidget(ui.Underglow(card) if item is coming else card)   # the next stream glows

    def stream_card(self, item, first=False):
        now = datetime.now()
        skipped = item["skipped"]
        card = ui.card("off" if skipped else "next" if first else "")
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 14, 16, 14)
        row.setSpacing(16)
        row.addWidget(ui.DateBlock(item["when"], dim=skipped), 0, Qt.AlignTop)
        mid = QVBoxLayout()
        mid.setSpacing(5)
        title = ui.label(item["title"] or "(no title)", "big", wrap=True)
        mid.addWidget(title)
        missing = [d for d, e in item["targets"] if not (e and (e["status"] == "created" or e.get("turn")))]
        unsent = any(e and e.get("unsent") for _, e in item["targets"])
        if skipped:
            state = "Skipped: will not be created"
        elif not item["targets"]:
            state = "No destination chosen"
        elif unsent:
            state = "Scheduled, but a change is not sent yet"
        elif not missing:
            state = "Scheduled everywhere"
        elif item["create_at"] <= now:
            state = "Due now"
        else:
            state = f"Will be created {short_day(item['create_at'], self.clock)}"
        edited = "  ·  Edited for this date" if item["overridden"] else ""
        mid.addWidget(ui.label(f"{item['schedule']['name']}  ·  {titles.format_time(item['when'], self.clock)}"
                               f"  ·  {state}{edited}", "sub", wrap=True))
        tag = church_tag(item)
        if tag:
            why = item["picture_why"]
            day_row = QHBoxLayout()
            # a long tag is cut short at the right rather than widening the page; the tooltip has it all
            day_chip = ui.elided_chip(tag, "warn" if "missing" in why or why.startswith("No ") else "",
                                      tag if why in tag else f"{tag}\n{why}")
            day_row.addWidget(day_chip)
            day_row.addStretch(1)
            mid.addLayout(day_row)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for dest, entry in item["targets"]:
            name = KIND_NAMES[dest["kind"]]
            if skipped:
                chips.addWidget(ui.chip(name))
            elif entry and entry["status"] == "created":
                url = entry.get("url")
                done_word = DONE_WORDS.get(dest["kind"], "Updated")
                chips.addWidget(ui.chip(f"✓  {name} · {done_word}", "ok", "Open it in the browser" if url else "",
                                        (lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u))) if url else None))
            elif entry and entry.get("waiting"):
                chips.addWidget(ui.chip(f"{name} · Next in line", "", entry.get("note", "")) if entry.get("turn") else
                                ui.chip(f"{name} · Waiting for YouTube", "warn", entry.get("note", "")))
            elif entry and entry["status"] == "failed":
                chips.addWidget(ui.chip(f"{name} · Failed", "no", entry.get("note", "")))
            else:
                chips.addWidget(ui.chip(f"{name} · Planned"))
        chips.addStretch(1)
        mid.addLayout(chips)
        for dest, entry in item["targets"]:
            if entry and not skipped and not entry.get("waiting") and entry["status"] != "deleted" and (
                    entry["status"] == "failed" or entry.get("note")):
                mid.addWidget(ui.label(f"{KIND_NAMES[dest['kind']]}: {entry['note']}",
                                       "error" if entry["status"] == "failed" or entry.get("unsent") else "small",
                                       wrap=True))
        encoder = self.store.encoder(item["schedule"].get("encoder_id"))
        if encoder and not skipped:
            mid.addWidget(self.obs_line(item, encoder))
        row.addLayout(mid, 1)
        buttons = QVBoxLayout()
        buttons.setSpacing(6)
        if not skipped:
            if missing:
                buttons.addWidget(ui.button("Schedule now", "mini", lambda: self.schedule_now(item),
                                            "Create it on the platforms right away"))
            elif item["targets"]:
                buttons.addWidget(ui.button("Update now", "mini", lambda: self.update_now(item),
                                            "Send the title, description and time again, and put back whatever "
                                            "is missing"))
            buttons.addWidget(ui.button("Edit", "mini", lambda: self.edit(item),
                                        "Another title, description or time for this one stream"))
        if encoder and not skipped:
            buttons.addWidget(ui.button("Check OBS", "mini", lambda: self.check_obs(item),
                                        f"See now whether OBS on {encoder['name']} is open and set to this "
                                        "stream's key. No alert is sent."))
        on_youtube = any(e and e["status"] == "created" and d["kind"] == "youtube" for d, e in item["targets"])
        if on_youtube and not skipped:
            buttons.addWidget(ui.button("Cancel", "mini", lambda: self.cancel(item),
                                        "Delete this stream from YouTube and skip this date"))
        elif missing or skipped or not item["targets"]:
            buttons.addWidget(ui.button("Restore" if skipped else "Skip", "mini", lambda: self.skip(item, not skipped)))
        buttons.addStretch(1)
        row.addLayout(buttons)
        return card

    def obs_line(self, item, encoder):
        found = engine.obs_state(self.store).get(engine.obs_key(item))
        if found and "ok" in found:
            at = titles.format_time(datetime.fromisoformat(found["at"]), self.clock)
            summary = engine.obs_summary(found)
            head = "" if encoder["name"] in summary else f"OBS on {encoder['name']}: "
            text = f"{head}{'✓  ' if found['ok'] else ''}{summary}  (checked {at})"
            return ui.label(text, "good" if found["ok"] else "error", wrap=True)
        if found and "opened" in found:
            return ui.label(f"OBS on {encoder['name']}: {found['opened']['text']}",
                            "error" if found["opened"]["result"] == "failed" else "small", wrap=True)
        first = engine.obs_first_check(item)
        return ui.label(f"OBS on {encoder['name']}: checked from {short_day(first, self.clock)}", "small", wrap=True)

    def check_obs(self, item):
        self.window_.work(lambda: engine.obs_check_now(self.store, self.vault, item=item) and [], loud=True)

    def override(self, item):
        return item["schedule"].setdefault("overrides", {}).setdefault(item["date"], {})

    def edit(self, item):
        dialog = OverrideDialog(self, self.store, item)
        if dialog.exec():
            overrides = item["schedule"].setdefault("overrides", {})
            if dialog.result:
                overrides[item["date"]] = dialog.result
            else:
                overrides.pop(item["date"], None)
            self.store.save()
            self.refresh()
            # it is on the platforms already, or is being created with the old words right now: change it there
            if dialog.exists or self.window_.busy:
                self.window_.work(lambda: self.send_edit(item))

    def send_edit(self, item):
        """Send an edited stream to where it exists. Looked up when it runs: work before it may have created it."""
        fresh = engine.find(self.store, item["schedule"]["id"], item["date"])
        if fresh and any(e and e["status"] == "created" for _, e in fresh["targets"]):
            return engine.sync(self.store, self.vault, fresh)
        return []

    def update_now(self, item):
        self.window_.work(lambda: engine.sync(self.store, self.vault, item))

    def cancel(self, item):
        if not ui.ask(self, "Cancel stream", f"Delete “{item['title']}” from YouTube and skip this date?\n\nThe "
                      "link people may already have stops working, and this cannot be undone. Restore creates "
                      "a new stream with a new link."):
            return

        def job():
            problems = engine.cancel(self.store, self.vault, item)
            if problems:
                raise net.ApiError("The stream could not be deleted. " + " ".join(problems))
            return []
        self.window_.work(job, loud=True)

    def skip(self, item, on):
        over = self.override(item)
        over["skip"] = on
        if not on:
            del over["skip"]
            if not over:
                del item["schedule"]["overrides"][item["date"]]
        self.store.save()
        self.refresh()

    def schedule_now(self, item):
        if not ui.ask(self, "Schedule now", f"Create “{item['title']}” on the platforms now?"):
            return
        self.window_.work(lambda: engine.create_now(self.store, self.vault, item))


class SchedulesPage(Page):
    def __init__(self, window):
        super().__init__(window, "Schedules", "A schedule repeats every week, or is for one stream, and remembers the "
                                              "title and description.")
        self.actions.addWidget(ui.button("New schedule", "primary", lambda: self.edit(None)))

    def fill(self):
        if not self.store.schedules:
            self.empty("No schedule yet", "Example: every Sunday at 8:00 AM, created the Saturday before, titled "
                       "“Sunday Service - {date}”.", ui.button("New schedule", "primary", lambda: self.edit(None)))
        for s in self.store.schedules:
            card = ui.card()
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 16, 14)
            row.setSpacing(14)
            mid = QVBoxLayout()
            mid.setSpacing(5)
            mid.addWidget(ui.label(s["name"], "big"))
            mid.addWidget(ui.label(recurrence.describe(s, self.clock), "sub", wrap=True))
            template = ui.label(s["title"], wrap=True)
            template.setFont(ui.fixed_font(10))
            mid.addWidget(template)
            chips = QHBoxLayout()
            chips.setSpacing(6)
            dests = [d for d in (self.store.destination(i) for i in s["destinations"])
                     if d and d["kind"] in engine.ENABLED]
            if recurrence.ended(s, datetime.now()):
                chips.addWidget(ui.chip("Finished: you can delete it"))
            for d in dests:
                chips.addWidget(ui.chip(f"{KIND_NAMES[d['kind']]} · {d['name']}"))
            if not dests:
                chips.addWidget(ui.chip("No destination chosen", "warn"))
            chips.addStretch(1)
            mid.addLayout(chips)
            row.addLayout(mid, 1)
            switch = ui.Switch(s.get("enabled", True))
            switch.setToolTip("Switch the schedule on or off")
            switch.toggled.connect(lambda on, s=s: self.enable(s, on))
            row.addWidget(switch, 0, Qt.AlignTop)
            row.addWidget(ui.button("Edit", "mini", lambda _=False, s=s: self.edit(s)), 0, Qt.AlignTop)
            row.addWidget(ui.button("Copy", "mini", lambda _=False, s=s: self.copy(s),
                                    "A new schedule like this one, e.g. next year's service on another date. "
                                    "Nothing is saved until you press Save."), 0, Qt.AlignTop)
            delete = ui.button("Delete", "mini", lambda _=False, s=s: self.delete(s))
            row.addWidget(delete, 0, Qt.AlignTop)
            self.col.addWidget(card)

    def enable(self, schedule, on):
        schedule["enabled"] = on
        self.store.save()
        self.window_.side_status()

    def edit(self, schedule, copy_of=None):
        dialog = ScheduleDialog(self, self.store, schedule, copy_of=copy_of)
        if dialog.exec():
            if schedule:
                self.store.schedules[self.store.schedules.index(schedule)] = dialog.schedule
            else:
                self.store.schedules.append(dialog.schedule)
            self.store.save()
            self.refresh()
            self.window_.side_status()

    def copy(self, schedule):
        """Open a copy of a schedule as a new one; it is added only if the user saves it."""
        self.edit(None, copy_of=schedule)

    def delete(self, schedule):
        if not ui.ask(self, "Delete schedule", f"Delete “{schedule['name']}”?"):
            return
        existing = engine.created_of(self.store, schedule)
        if existing and ui.ask(self, "Delete schedule",
                               f"It has {len(existing)} coming stream{'s' if len(existing) != 1 else ''} on YouTube "
                               "already. Delete those from YouTube too?\n\nNo: they stay on YouTube as they are."):
            def job():
                problems = [p for item in existing for p in engine.cancel(self.store, self.vault, item)]
                if problems:
                    raise net.ApiError("The schedule was kept, because a stream could not be deleted. "
                                       + " ".join(problems))
                self.store.schedules.remove(schedule)
                self.store.save()
                return []
            self.window_.work(job, loud=True)
            return
        self.store.schedules.remove(schedule)
        self.store.save()
        self.refresh()
        self.window_.side_status()


class DestinationsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Destinations", "Where your streams are scheduled. A guide takes you through each step.")
        self.actions.addWidget(ui.button("Add YouTube", "primary", lambda: self.add(YouTubeWizard)))
        site = ui.button("Add a website", "primary")
        menu = QMenu(site)
        menu.addAction("Wix website", lambda: self.add(WixWizard))
        menu.addAction("WordPress website", lambda: self.add(WordPressWizard))
        menu.addAction("Another service (webhook)", lambda: self.add(WebhookWizard))
        site.setMenu(menu)
        self.actions.addWidget(site)
        self.actions.addWidget(ui.button("Add OBS", "", self.add_encoder,
                                         "Let the app look at OBS on this or another computer before services"))
        self.results = {}

    def fill(self):
        if not self.store.destinations:
            self.empty("Nothing connected yet", "Add a YouTube channel first. A website can then show its "
                       "streams. You can add several of each.")
        health = notify.settings(self.store)["health"]
        for d in self.store.destinations:
            card = ui.card()
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 16, 14)
            row.setSpacing(14)
            row.addWidget(ui.Icon(d["kind"], 34), 0, Qt.AlignTop)
            mid = QVBoxLayout()
            mid.setSpacing(4)
            mid.addWidget(ui.label(d["name"], "big"))
            if d["kind"] == "youtube":
                o = d.get("options", {})
                detail = (f"YouTube channel  ·  {o.get('privacy', 'public').capitalize()}  ·  "
                          f"Stream key: {o.get('stream_title') or 'chosen in YouTube Studio'}")
            elif d["kind"] == "wix":
                o = d.get("options", {})
                detail = (f"Wix website  ·  collection {o.get('collection')}  ·  item “{o.get('item_title')}”  ·  "
                          f"{'publishes the site' if o.get('publish') else 'shows the YouTube stream'}")
            elif d["kind"] == "wordpress":
                o = d.get("options", {})
                detail = (f"WordPress website  ·  {d.get('account_id', '').split('//')[-1]}  ·  pattern "
                          f"“{o.get('pattern_title')}”")
            elif d["kind"] == "webhook":
                detail = "A web address that is told about each new YouTube stream"
            else:
                detail = "Facebook Page  ·  switched off in this version"
            mid.addWidget(ui.label(detail, "sub", wrap=True))
            off = d["kind"] not in engine.ENABLED
            kind, text = self.results.get(d["id"], ("error", health[d["id"]]) if d["id"] in health else
                                          ("small", f"Sign-in kept in {self.vault.where()}"))
            if off:
                kind, text = "small", ("Facebook no longer lets an app schedule a live video with a Page's persistent "
                                       "stream key, so schedules skip this destination. You can remove it.")
            mid.addWidget(ui.label(text, kind, wrap=True))
            row.addLayout(mid, 1)
            if not off:
                row.addWidget(ui.button("Test", "mini", lambda _=False, d=d: self.test(d),
                                        "Ask the platform whether the saved sign-in still works"), 0, Qt.AlignTop)
            if d["kind"] == "youtube":
                row.addWidget(ui.button("Options", "mini", lambda _=False, d=d: self.options(d)), 0, Qt.AlignTop)
            if not off:
                row.addWidget(ui.button("Reconnect", "mini", lambda _=False, d=d: self.reconnect(d),
                                        "Go through the guide again and save a new sign-in. The schedules that "
                                        "send here stay as they are."), 0, Qt.AlignTop)
            row.addWidget(ui.button("Remove", "mini", lambda _=False, d=d: self.remove(d)), 0, Qt.AlignTop)
            self.col.addWidget(card)
        if self.store.encoders:
            self.col.addWidget(ui.label("OBS", "caps"))
        for e in self.store.encoders:
            self.col.addWidget(self.encoder_card(e))
        self.col.addWidget(ui.callout(
            "Where your sign-ins are kept",
            f"Tokens and client secrets are stored in <b>{self.vault.where()}</b>, encrypted with your login to this "
            "computer. They are never written to the app's settings file, and each is sent only to its own "
            "platform (Google, your website, or OBS on your network). Removing a destination deletes its sign-in "
            "from this computer."))

    def encoder_card(self, e):
        card = ui.card()
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 14, 16, 14)
        row.setSpacing(14)
        row.addWidget(ui.Icon("obs", 34), 0, Qt.AlignTop)
        mid = QVBoxLayout()
        mid.setSpacing(4)
        mid.addWidget(ui.label(e["name"], "big"))
        where = "This computer" if e.get("local") else f"{e['host']}"
        mid.addWidget(ui.label(f"OBS Studio  ·  {where}  ·  port {e['port']}", "sub", wrap=True))
        kind, text = self.results.get(e["id"], ("small", f"Password kept in {self.vault.where()}" if e.get("auth", True)
                                                 else "OBS asks for no password"))
        mid.addWidget(ui.label(text, kind, wrap=True))
        row.addLayout(mid, 1)
        row.addWidget(ui.button("Test", "mini", lambda _=False, e=e: self.test_encoder(e),
                                "Connect to OBS now and show what it answers"), 0, Qt.AlignTop)
        row.addWidget(ui.button("Change", "mini", lambda _=False, e=e: self.change_encoder(e),
                                "Go through the guide again: another address, port or password"), 0, Qt.AlignTop)
        row.addWidget(ui.button("Remove", "mini", lambda _=False, e=e: self.remove_encoder(e)), 0, Qt.AlignTop)
        return card

    def add_encoder(self):
        wizard = ObsWizard(self, self.store, self.vault)
        if wizard.exec():
            self.refresh()

    def change_encoder(self, encoder):
        """Run the guide again; the encoder keeps its id, so the schedules that use it stay with it."""
        wizard = ObsWizard(self, self.store, self.vault, existing=encoder)
        if not wizard.exec():
            return
        new = wizard.destination
        self.store.encoders.remove(new)
        try:
            if new.get("auth"):
                self.vault.move("obs", new["id"], encoder["id"])
            else:
                self.vault.forget(encoder["id"], "obs")
        except vault_module.VaultError as exc:
            self.vault.forget(new["id"], "obs")
            ui.tell(self, "Change OBS", f"{exc}\n\nNothing was changed.")
            return
        new["id"] = encoder["id"]
        self.store.encoders[self.store.encoders.index(encoder)] = new
        self.results.pop(encoder["id"], None)
        self.store.save()
        self.refresh()

    def test_encoder(self, encoder):
        self.results[encoder["id"]] = ("small", "Connecting ...")
        self.refresh()

        def done(line, error):
            self.results[encoder["id"]] = ("error", str(error)) if error else ("good", f"✓  Works: {line}")
            self.refresh()
        ui.run_async(lambda: engine.test_encoder(self.vault, encoder), done)

    def remove_encoder(self, encoder):
        users = [s["name"] for s in self.store.schedules if s.get("encoder_id") == encoder["id"]]
        more = f" These schedules will no longer check OBS: {', '.join(users)}." if users else ""
        if not ui.ask(self, "Remove OBS", f"Remove “{encoder['name']}” and delete its password from this computer?"
                                          f"{more} Nothing changes in OBS itself."):
            return
        self.vault.forget(encoder["id"], "obs")
        self.store.encoders.remove(encoder)
        for s in self.store.schedules:
            if s.get("encoder_id") == encoder["id"]:
                s.pop("encoder_id")
        self.store.save()
        self.refresh()

    def add(self, wizard_class):
        wizard = wizard_class(self, self.store, self.vault)
        if wizard.exec():
            self.refresh()
            if self.store.schedules and wizard.destination["kind"] == "youtube" and ui.ask(
                    self, "Add to schedules", f"Send every existing schedule to “{wizard.destination['name']}” too?"):
                for s in self.store.schedules:
                    s["destinations"].append(wizard.destination["id"])
                self.store.save()

    def reconnect(self, dest):
        """Run the guide again and give the new sign-in to this destination, which keeps its id (so its
        schedules and history stay with it)."""
        wizard = WIZARDS[dest["kind"]](self, self.store, self.vault)
        wizard.defaults = dest.get("options")
        if dest["kind"] == "youtube":
            wizard.client_id.setText(dest.get("client_id", ""))
        if not wizard.exec():
            return
        new = wizard.destination
        try:
            self.vault.move(dest["kind"], new["id"], dest["id"])
        except vault_module.VaultError as exc:
            ui.tell(self, "Reconnect", f"{exc}\n\nThe new sign-in was added as a separate destination.")
            self.refresh()
            return
        self.store.destinations.remove(new)
        new["id"] = dest["id"]
        self.store.destinations[self.store.destinations.index(dest)] = new
        notify.settings(self.store)["health"].pop(dest["id"], None)
        self.results.pop(dest["id"], None)
        self.store.save()
        self.window_.refresh()

    def options(self, dest):
        dialog = YouTubeOptionsDialog(self, dest)
        if dialog.exec():
            dest["options"] = dialog.options.value()
            self.store.save()
            self.refresh()

    def test(self, dest):
        self.results[dest["id"]] = ("small", "Testing ...")
        self.refresh()

        def done(name, error):
            self.results[dest["id"]] = ("error", str(error)) if error else ("good", f"✓  Works: connected to “{name}”")
            if not error:
                notify.settings(self.store)["health"].pop(dest["id"], None)
            self.refresh()
        ui.run_async(lambda: engine.test_destination(self.vault, dest), done)

    def remove(self, dest):
        if not ui.ask(self, "Remove destination", f"Remove “{dest['name']}” and delete its sign-in from this "
                                                  "computer? Streams already created stay on the platform."):
            return
        self.vault.forget(dest["id"], dest["kind"])
        notify.settings(self.store)["health"].pop(dest["id"], None)
        self.store.destinations.remove(dest)
        for s in self.store.schedules:
            if dest["id"] in s["destinations"]:
                s["destinations"].remove(dest["id"])
        self.store.save()
        self.refresh()


class HistoryPage(Page):
    COLUMNS = ["Stream", "Destination", "Title", "Result", "Created"]

    def __init__(self, window):
        super().__init__(window, "History", "Every stream the app created, or tried to create.")
        self.open_button = ui.button("Open", clicked=self.open)
        self.copy_button = ui.button("Copy link", clicked=self.copy)
        self.key_button = ui.button("Copy Facebook stream key", clicked=self.key,
                                    tip="The address and key for your encoder. Fetched now; never saved.")
        self.key_button.setVisible("facebook" in engine.ENABLED)
        for b in (self.open_button, self.copy_button, self.key_button):
            self.actions.addWidget(b)
        self.table = None

    def fill(self):
        if not self.store.history:
            self.table = None
            self.empty("Nothing yet", "Created streams are listed here, with a link to each.")
            self.selected()
            return
        t = self.table = QTableWidget(len(self.store.history), len(self.COLUMNS))
        t.setHorizontalHeaderLabels(self.COLUMNS)
        t.verticalHeader().hide()
        t.setShowGrid(False)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.verticalHeader().setDefaultSectionSize(40)
        t.horizontalHeader().setHighlightSections(False)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for row, e in enumerate(self.store.history):
            when, at = datetime.fromisoformat(e["when"]), datetime.fromisoformat(e["at"])
            ok = e["status"] == "created"
            result = (f"✓ {DONE_WORDS.get(e['kind'], 'Updated')}" if ok else "Deleted" if e["status"] == "deleted"
                      else "Waiting" if e.get("waiting") else "Failed")
            cells = [short_day(when, self.clock), f"{KIND_NAMES.get(e['kind'], e['kind'])} · {e['destination_name']}",
                     e["title"], result,
                     short_day(at, self.clock) if at.year > 2000 else ""]   # 2000: marked to be done again
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setToolTip(e.get("note") or text if column == 3 else text)
                if column == 3:
                    cell.setForeground(QColor(ui.colors["ok" if ok else "no" if result == "Failed" else "sub"]))
                t.setItem(row, column, cell)
        header = t.horizontalHeader()
        for column, mode in enumerate([QHeaderView.ResizeToContents, QHeaderView.Stretch, QHeaderView.Stretch,
                                       QHeaderView.ResizeToContents, QHeaderView.ResizeToContents]):
            header.setSectionResizeMode(column, mode)
        t.setMinimumHeight(min(560, 46 + 40 * len(self.store.history)))
        t.itemSelectionChanged.connect(self.selected)
        self.col.addWidget(t)
        self.note = ui.label("", "sub", wrap=True)
        self.col.addWidget(self.note)
        t.selectRow(0)

    def entry(self):
        if self.table is None or not self.table.selectionModel().selectedRows():
            return None
        return self.store.history[self.table.selectionModel().selectedRows()[0].row()]

    def selected(self):
        e = self.entry()
        if self.table is not None:
            self.note.setObjectName("error" if e and e["status"] == "failed" and not e.get("waiting") else "sub")
            ui.set_prop(self.note, "x", 1)
            self.note.setText((e.get("note") or f"Attempts: {e.get('attempts', 1)}") if e else "")
        self.open_button.setEnabled(bool(e and e.get("url")))
        self.copy_button.setEnabled(bool(e and e.get("url")))
        self.key_button.setEnabled(bool(e and e["kind"] == "facebook" and e.get("remote_id")))

    def open(self):
        QDesktopServices.openUrl(QUrl(self.entry()["url"]))

    def copy(self):
        QGuiApplication.clipboard().setText(self.entry()["url"])

    def key(self):
        e = self.entry()

        def done(address, error):
            if error or not address:
                ui.tell(self, "Stream key", str(error) if error else "Facebook gave no stream address for this video.")
                return
            QGuiApplication.clipboard().setText(address)
            ui.tell(self, "Stream key", "The stream address (with its key) is on the clipboard. Paste it into your "
                                        "encoder.\n\nTreat it like a password: anyone who has it can stream to "
                                        "your Page.")
        ui.run_async(lambda: facebook.stream_address(e["remote_id"], self.vault.get(e["destination_id"], "page_token")),
                     done)


class AlertsPage(Page):
    """Being told when the app needs you: where messages go, and which ones."""
    ABOUT = {"email": "To one or more email addresses, sent through a mail account of yours.",
             "discord": "To a channel of your Discord server.",
             "slack": "To a channel of your Slack workspace.",
             "pushover": "To your phone, as a notification with a sound."}
    EVENTS = [("failed", "A stream could not be scheduled",
               "At once, when a stream fails to be created, or its start came without it. Told once per stream."),
              ("signin", "A sign-in stopped working",
               "Once a day the app asks each destination whether its sign-in still works, so you hear of a "
               "revoked sign-in before the next stream is due."),
              ("summary", "Weekly summary",
               "The streams of the coming seven days and whether each one is in place. Silence then means "
               "something is wrong."),
              ("obs", "OBS is not ready",
               "Before a service whose schedule names an OBS: OBS is not open, or not set to the stream key the "
               "YouTube stream is bound to. Told again at the later check if it still is not, and told when it "
               "is fixed."),
              ("pictures", "A season has no picture yet",
               "A stream, or a season's channel banner, within the next 14 days has no picture for its season or "
               "feast day yet, so the schedule's own is used. Told once."),
              ("created", "A stream was scheduled", "Each new stream with its link, for example to share it.")]

    def __init__(self, window):
        super().__init__(window, "Alerts", "Be told when a stream needs you, without looking at this computer.")
        self.results = {}

    def fill(self):
        cfg = notify.settings(self.store)
        if cfg["last_error"]:
            self.col.addWidget(ui.callout("A message could not be sent", cfg["last_error"].replace("<", "&lt;"),
                                          "warn", "warn"))
        if not cfg["channels"]:
            self.col.addWidget(ui.callout(
                "Nothing is set up yet",
                "Choose at least one way to be told below. A guide takes you through each step. Until then the "
                "app only shows messages on this computer, in the tray.", icon="alerts"))
        self.col.addWidget(ui.label("WHERE TO SEND", "caps"))
        for channel, name in notify.CHANNELS.items():
            conf = cfg["channels"].get(channel)
            card = ui.card()
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 12, 16, 12)
            row.setSpacing(14)
            row.addWidget(ui.Icon(channel, 30), 0, Qt.AlignTop)
            mid = QVBoxLayout()
            mid.setSpacing(3)
            mid.addWidget(ui.label(name, "big"))
            detail = self.ABOUT[channel]
            if conf and channel == "email":
                detail = f"From {conf.get('user')} to {conf.get('to')}"
            mid.addWidget(ui.label(detail, "sub", wrap=True))
            kind, text = self.results.get(channel, ("small", f"Set up. Its key is kept in {self.vault.where()}."
                                                    if conf else "Not set up"))
            mid.addWidget(ui.label(text, kind, wrap=True))
            row.addLayout(mid, 1)
            if conf:
                switch = ui.Switch(conf.get("on", True))
                switch.setToolTip("Send messages this way")
                switch.toggled.connect(lambda on, c=channel: self.switch(c, on))
                row.addWidget(switch, 0, Qt.AlignTop)
                row.addWidget(ui.button("Test", "mini", lambda _=False, c=channel: self.test(c),
                                        "Send a test message now"), 0, Qt.AlignTop)
            row.addWidget(ui.button("Change" if conf else "Set up", "mini" if conf else "primary",
                                    lambda _=False, c=channel: self.setup(c)), 0, Qt.AlignTop)
            if conf:
                row.addWidget(ui.button("Remove", "mini", lambda _=False, c=channel: self.remove(c)), 0, Qt.AlignTop)
            self.col.addWidget(card)

        rows = []
        for key, name, hint in self.EVENTS:
            switch = ui.Switch(cfg["events"][key])
            switch.toggled.connect(lambda on, k=key: self.set_event(k, on))
            widget = switch
            if key == "summary":
                widget = QWidget()
                line = QHBoxLayout(widget)
                line.setContentsMargins(0, 0, 0, 0)
                line.setSpacing(8)
                day = QComboBox()
                for i, text in enumerate(titles.WEEKDAYS):
                    day.addItem(text, i)
                day.setCurrentIndex(int(cfg["summary_day"]))
                day.currentIndexChanged.connect(lambda i: self.set("summary_day", i))
                at = time_edit(cfg["summary_time"], self.clock)
                at.timeChanged.connect(lambda t: self.set("summary_time", t.toString("HH:mm")))
                send = ui.button("Send it now", "mini", self.summary_now, "Send this week's summary now, to see it")
                for w in (day, at, send, switch):
                    line.addWidget(w)
            rows.append((name, hint, widget))
        self.section("What to send", rows)
        self.col.addWidget(ui.callout(
            "The computer must be on for this too",
            "Messages are sent by this app from this computer, straight to the service you chose. If the "
            "computer is off, nothing can tell you so: the weekly summary is the check that it is still at work.",
            icon="upcoming"))

    def set(self, key, value):
        notify.settings(self.store)[key] = value
        self.store.save()

    def set_event(self, key, on):
        notify.settings(self.store)["events"][key] = on
        self.store.save()

    def switch(self, channel, on):
        notify.settings(self.store)["channels"][channel]["on"] = on
        self.store.save()

    def setup(self, channel):
        if NOTIFY_WIZARDS[channel](self, self.store, self.vault).exec():
            self.results.pop(channel, None)
            self.refresh()

    def remove(self, channel):
        if ui.ask(self, "Remove", f"Stop sending by {notify.CHANNELS[channel]} and delete its key from this computer?"):
            notify.forget(self.store, self.vault, channel)
            self.results.pop(channel, None)
            self.refresh()

    def test(self, channel):
        self.results[channel] = ("small", "Sending ...")
        self.refresh()
        config = notify.settings(self.store)["channels"][channel]

        def done(_, error):
            self.results[channel] = ("error", str(error)) if error else ("good", "✓  Sent. Check that it arrived.")
            self.refresh()
        ui.run_async(lambda: notify.send_one(channel, config, self.vault, "Test from Stream Scheduler",
                                             "This is how you will be told when a stream needs you."), done)

    def summary_now(self):
        if not notify.active(self.store):
            ui.tell(self, "Weekly summary", "Set up a way to be told first.")
            return

        def done(count, error):
            cfg = notify.settings(self.store)
            ui.tell(self, "Weekly summary", "Sent." if count else str(error or cfg["last_error"]))
            self.refresh()
        ui.run_async(lambda: notify.send(self.store, self.vault, "Your streams this week",
                                         notify.summary_text(self.store, datetime.now())), done)


class SettingsPage(Page):
    def __init__(self, window):
        super().__init__(window, "Settings", f"{paths.APP_NAME} {paths.VERSION}")

    def fill(self):
        s = self.store.settings
        theme = ui.Segments([("auto", "Auto"), ("light", "Light"), ("dark", "Dark")], s["theme"])
        theme.changed.connect(lambda key: self.window_.set_theme(key))
        moves = ui.Switch(s.get("motion", True))
        moves.toggled.connect(self.set_motion)
        clock = ui.Segments([("12", "8:00 AM"), ("24", "08:00")], s["clock"])
        clock.changed.connect(lambda key: self.set("clock", key))
        tray = ui.Switch(s["tray"])
        tray.toggled.connect(lambda on: self.set("tray", on))
        auto = ui.Switch(autostart.is_enabled())
        auto.toggled.connect(self.set_autostart)
        folder = ui.button("Open folder", clicked=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(paths.data_dir())))
        newer = ui.Switch(s.get("update_check", True))
        newer.toggled.connect(lambda on: self.set("update_check", on))
        new = updates.available(self.store)
        look = ui.button("Check now", clicked=self.check_update)
        backup = QWidget()
        line = QHBoxLayout(backup)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        line.addWidget(ui.button("Save a backup ...", clicked=self.backup))
        line.addWidget(ui.button("Restore ...", clicked=self.restore))
        self.section("Look", [("Theme", "Auto follows your system.", theme),
                              ("Animations", "A page fades in, the next stream glows softly, and a light runs "
                               "along the top while the app is working. Switch off for a still window.", moves),
                              ("Times", "How times are shown, and written by {time}.", clock)])
        self.col.addWidget(churchui.ChurchYearSection(self.store, self.window_.side_status))
        self.section("Running in the background", [
            ("Keep running when the window is closed",
             "The app stays in the tray (menu bar) so streams are still scheduled.", tray),
            ("Start when I log in", "Starts hidden in the tray. Without this, open the app before a stream is due; "
                                    "it catches up on what it missed.", auto)])
        if winsetup.supported():
            self.unattended_section()
        self.section("New versions", [
            ("Tell me about new versions", "Once a day the app asks GitHub for this project's list of releases. "
             "Nothing about you is sent, and nothing is downloaded or installed by itself.", newer),
            (f"This is version {paths.VERSION}", f"Version {new['version']} is available: see the Upcoming page."
             if new else "No newer version is known.", look)])
        self.section("Your data", [
            ("Settings and history", f"{paths.data_dir()}\nNo passwords or tokens are in this folder.", folder),
            ("Backup", "One file with your schedules, destinations, history and settings, to keep or to move to "
             "another computer. Your season and feast day pictures are in it; sign-ins are not.", backup),
            ("Sign-ins", f"Kept in {self.vault.where()}. Remove a destination to delete its sign-in.", None)])
        report = QWidget()
        line = QHBoxLayout(report)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        line.addWidget(ui.button("Copy diagnostics", clicked=self.copy_diagnostics))
        line.addWidget(ui.button("Open the log", clicked=self.open_log))
        self.section("When something goes wrong", [
            ("Problem report", "The app keeps a small log on this computer and sends it nowhere. Copy diagnostics "
             "puts the version, your system and the end of the log on the clipboard, without titles, names or "
             "sign-ins, to paste into a report.", report)])
        self.section("About", [
            (f"{paths.APP_NAME} {paths.VERSION}", f"{paths.COPYRIGHT}. Published by {paths.PUBLISHER}. "
             "Free software under the MIT License.",
             ui.button("About ...", clicked=lambda: AboutDialog(self).exec()))])
        self.col.addWidget(ui.callout(
            "The computer must be on", "Streams are created by this computer at the time you chose. If it is "
            "asleep or off at that time, the app creates them as soon as it runs again, as long as the stream is "
            "still more than 10 minutes away.", icon="upcoming"))

    def copy_diagnostics(self):
        QGuiApplication.clipboard().setText(applog.diagnostics(self.store))
        ui.tell(self, "Copy diagnostics", "Copied. Paste it into your report, and read it through before you send it.")

    def open_log(self):
        os.makedirs(applog.folder(), exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(applog.folder()))

    def set(self, key, value):
        self.store.settings[key] = value
        self.store.save()

    def unattended_section(self):
        """Settings → Unattended PC (Windows): automatic sign-in, the lock after it, waking before streams."""
        state = winsetup.autologon_state()
        mine = winsetup.autologon_is_mine()
        if mine:
            hint = (f"On for {winsetup.account_name(state['domain'], state['user'])}: Windows signs in to this "
                    "account by itself at every start. Turning it off deletes the stored password.")
            button = ui.button("Turn off ...", clicked=self.unattended_off)
        elif state["on"]:
            hint = (f"Windows signs in to another account by itself "
                    f"({winsetup.account_name(state['domain'], state['user'])}). Set up from that account.")
            button = None
        else:
            hint = ("Off. Windows signs in to this account by itself at start-up, so OBS and this app can get "
                    "ready with nobody at the computer. Read what it changes first: it weakens this computer's "
                    "security.")
            button = ui.button("Set up ...", clicked=self.window_.open_unattended)
        lock = ui.Switch(winsetup.task_exists(winsetup.LOCK_TASK))
        lock.toggled.connect(self.set_lock)
        wake = ui.Switch(self.store.settings.get("wake_before_stream", False))
        wake.toggled.connect(self.set_wake)
        wake_hint = ("Wakes this computer from sleep a few minutes before each stream is created, and before OBS "
                     "is opened or checked. Not from a full shut-down.")
        if self.store.settings.get("wake_error"):
            wake_hint += f"\nNot working: {self.store.settings['wake_error']}"
        self.section("Unattended PC", [
            ("Automatic sign-in", hint, button),
            ("Lock right after it starts", "Locks the automatic sign-in at start-up within seconds. A person who "
                                           "signs in later is not locked out.", lock),
            ("Wake before streams", wake_hint, wake)])

    def unattended_off(self):
        if not ui.ask(self, "Automatic sign-in", "Turn off automatic sign-in and delete the stored password? "
                                                 "Windows asks for administrator approval."):
            return
        code = winsetup.run_elevated(["autologon-off"])
        if code != winsetup.DONE:
            ui.tell(self, "Automatic sign-in", "Nothing was changed: the administrator approval was not given."
                    if code == winsetup.CANCELLED else "Automatic sign-in could not be turned off.")
        else:
            try:
                winsetup.set_lock_task(False)
            except winsetup.WinSetupError:
                pass
        self.refresh()

    def set_lock(self, on):
        try:
            winsetup.set_lock_task(on)
        except winsetup.WinSetupError as exc:
            ui.tell(self, "Lock right after it starts", str(exc))
        self.refresh()

    def set_wake(self, on):
        self.set("wake_before_stream", on)
        problem = winsetup.sync_wake(self.store)
        if problem:
            ui.tell(self, "Wake before streams", f"The wake task could not be made: {problem}")
        self.refresh()

    def set_motion(self, on):
        self.set("motion", on)
        ui.set_motion(on)
        self.window_.side_status()   # the menu's light starts or stops

    def check_update(self):
        def done(new, error):
            ui.tell(self, "New versions", str(error) if error else
                    f"Version {new['version']} is available. The Upcoming page has the link." if new else
                    f"You have the newest version ({paths.VERSION}).")
            self.refresh()
        ui.run_async(lambda: updates.check(self.store, force=True), done)

    def backup(self):
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        name = f"Stream Scheduler backup {datetime.now().strftime('%Y-%m-%d')}.json"
        path, _ = QFileDialog.getSaveFileName(self, "Save a backup", os.path.join(folder, name), "Backup (*.json)")
        if not path:
            return
        try:
            self.store.backup(path)
        except OSError as exc:
            ui.tell(self, "Backup", f"The file could not be written: {exc}")
            return
        ui.tell(self, "Backup", "Saved. The file holds no passwords or tokens: after restoring it on another "
                                "computer, use Reconnect on each destination.")

    def restore(self):
        if self.window_.busy:
            ui.tell(self, "Restore", "The app is working. Try again in a moment.")
            return
        folder = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        path, _ = QFileDialog.getOpenFileName(self, "Restore a backup", folder, "Backup (*.json)")
        if not path or not ui.ask(self, "Restore", "Replace the schedules, destinations, history and settings of "
                                                   "this computer with the backup's?\n\nWhat is here now is lost."):
            return
        try:
            gaps = self.store.restore(path)
        except (OSError, ValueError) as exc:
            ui.tell(self, "Restore", f"Nothing was changed. {exc}")
            return
        lost = [d["name"] for d in self.store.destinations if d["kind"] in engine.ENABLED and not all(
            self.vault.has(d["id"], n) for n in vault_module.SECRETS.get(d["kind"], []))]
        ui.apply_theme(QApplication.instance(), self.store.settings["theme"])
        self.window_.refresh()
        names = churchui.slot_names(self.store.settings["church_year"].get("tradition") or "")
        ui.tell(self, "Restore", "Restored." + (
            "\n\nThese pictures were not in the backup, so their places are empty: "
            + ", ".join(names.get(slot, slot) for slot in gaps) + "." if gaps else "") + (
            "\n\nThese destinations have no sign-in on this computer. Open Destinations and click Reconnect "
            "on each: " + ", ".join(lost) + "." if lost else "") + (
            "\n\nThe ways to be told (Alerts) also need their keys again: use Change on each."
            if notify.settings(self.store)["channels"] and not all(
                self.vault.has(vault_module.NOTIFY, n) for c in notify.settings(self.store)["channels"]
                for n in notify.SECRETS.get(c, [])) else ""))

    def set_autostart(self, on):
        try:
            autostart.set_enabled(on)
        except OSError as exc:
            ui.tell(self, "Start at login", f"The system refused: {exc}")
            self.refresh()
            return
        self.set("autostart", on)


def should_welcome(store):
    """True until the first-run welcome has been seen (finished or closed)."""
    return "welcomed" not in store.settings


class MainWindow(QMainWindow):
    PAGES = [("upcoming", "Upcoming", UpcomingPage), ("schedules", "Schedules", SchedulesPage),
             ("destinations", "Destinations", DestinationsPage), ("history", "History", HistoryPage),
             ("alerts", "Alerts", AlertsPage), ("settings", "Settings", SettingsPage)]

    def __init__(self, store, vault, background=True):
        super().__init__()
        self.store, self.vault = store, vault
        self.busy = False
        self.queue = []   # what the user asked for while the app was working: (fn, loud)
        self.last_check = None
        self.quitting = False
        self.told_tray = False
        self.told_version = ""
        self.welcome_wanted = background and should_welcome(store)
        self.unattended_open = False
        self.unattended_wizard = None
        self.welcome_pending = False
        self.setWindowTitle(paths.APP_NAME)
        self.resize(1120, 740)
        self.setMinimumSize(900, 600)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        ui.set_motion(store.settings.get("motion", True))
        whole = QVBoxLayout(root)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(0)
        self.beam = ui.Beam()   # the gradient line along the top; a light runs along it while working
        whole.addWidget(self.beam)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        whole.addLayout(row, 1)

        side = ui.Side()
        side.setFixedWidth(224)
        col = QVBoxLayout(side)
        col.setContentsMargins(14, 20, 14, 16)
        col.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 14)
        brand.setSpacing(10)
        brand.addWidget(ui.Logo(34))
        brand.addWidget(ui.label(paths.APP_NAME, "appname"), 1)
        col.addLayout(brand)
        self.stack = QStackedWidget()
        self.nav, self.pages = [], []
        for index, (icon, name, page_class) in enumerate(self.PAGES):
            b = ui.NavButton(icon, name)
            b.clicked.connect(lambda _=False, i=index: self.show_page(i))
            col.addWidget(b)
            self.nav.append(b)
            page = page_class(self)
            self.pages.append(page)
            self.stack.addWidget(page)
        col.addStretch(1)
        status = QHBoxLayout()
        status.setContentsMargins(4, 0, 0, 0)
        status.setSpacing(4)
        self.dot = ui.Dot()
        self.status = ui.label("", "small", wrap=True)
        status.addWidget(self.dot, 0, Qt.AlignTop)
        status.addWidget(self.status, 1)
        col.addLayout(status)
        row.addWidget(side)
        row.addWidget(self.stack, 1)
        self.curtain = ui.Curtain(self.stack)

        self.tray = None
        if background and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(ui.app_icon(), self)
            self.tray.setToolTip(paths.APP_NAME)
            menu = QMenu()
            menu.addAction("Open Stream Scheduler", self.open_window)
            menu.addAction("Check now", self.check_all)
            menu.addSeparator()
            menu.addAction("Quit", self.quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda why: self.open_window() if why == QSystemTrayIcon.Trigger else None)
            self.tray.show()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        if background:
            self.timer.start(CHECK_EVERY_MS)
            # on starting: see that what was created is still there, and catch up on what was missed
            QTimer.singleShot(1500, self.check_all)
        self.show_page(0)

    def show_page(self, index):
        other = index != self.stack.currentIndex()
        self.nav[index].setChecked(True)
        self.stack.setCurrentIndex(index)
        self.pages[index].refresh()
        self.side_status()
        if other:
            self.curtain.drop()   # the new page fades in

    def refresh(self):
        self.pages[self.stack.currentIndex()].refresh()
        self.side_status()

    def side_status(self):
        active = [s for s in self.store.schedules if s.get("enabled", True)]
        on = bool(active and self.store.destinations)
        self.dot.set_color("ok" if on else "off")
        if self.busy:
            text = "Working ..."
        elif not on:
            text = "Not scheduling yet"
        else:
            clock = self.store.settings.get("clock", "12")
            checked = f"\nLast check {titles.format_time(self.last_check, clock)}" if self.last_check else ""
            text = f"Auto-scheduling is on{checked}"
        self.status.setText(text)

    def set_theme(self, theme):
        self.store.settings["theme"] = theme
        self.store.save()
        ui.apply_theme(QApplication.instance(), theme)
        self.refresh()

    # ---- the work ----
    def check(self):
        """Every minute: create what is due (left to the next minute when the app is working)."""
        if self.busy:
            return
        self.work(lambda: self.background(engine.run_due))

    def check_all(self):
        """The Check now button: also see that what was created is still there."""
        if self.busy:
            return
        self.work(lambda: self.background(engine.check))

    def background(self, fn):
        """A round of the app's own work: the scheduling, then telling about it, then (once a day) a look
        for a newer version. Runs off the window's thread."""
        entries = fn(self.store, self.vault)
        try:
            entries = entries + engine.banner_due(self.store, self.vault)
        except Exception as exc:   # never in the way of the scheduling
            notify.settings(self.store)["last_error"] = f"Unexpected error: {type(exc).__name__}: {exc}"
            applog.LOG.exception("Unexpected error in the banner")
        try:
            engine.open_obs(self.store, self.vault)   # before the checks, which then find it open
        except Exception:   # never in the way of the scheduling
            applog.LOG.exception("Unexpected error while opening OBS")
        if winsetup.supported():
            try:
                winsetup.sync_wake(self.store)
            except Exception:
                applog.LOG.exception("Unexpected error in the wake task")
        notify.after(self.store, self.vault, entries)
        try:
            updates.check(self.store)
        except Exception:   # never in the way of the scheduling
            applog.LOG.exception("Unexpected error in the look for a new version")
        return entries

    def work(self, fn, loud=False):
        """Run engine work off the window's thread, one at a time, then show what happened. With loud,
        an error is also shown in a message box (for what the user just asked for). Asked while the app is
        working, it is done right after."""
        if self.busy:
            self.queue.append((fn, loud))
            return
        self.loud = loud
        self.busy = True
        self.pages[0].check_button.setEnabled(False)
        self.beam.set_busy(True)
        self.side_status()
        ui.run_async(fn, self.worked)

    def worked(self, entries, error):
        try:
            self.show_result(entries, error)
        finally:
            if self.queue and not self.busy:
                self.work(*self.queue.pop(0))

    def show_result(self, entries, error):
        self.busy = False
        self.beam.set_busy(False)
        self.last_check = datetime.now()
        self.pages[0].check_button.setEnabled(True)
        if isinstance(self.pages[self.stack.currentIndex()], SettingsPage):
            # Nothing on Settings depends on the scheduling, and redrawing it would delete what a file window
            # opened from it is waiting for (and fold the church year rows and jump the scroll every minute).
            self.side_status()
        else:
            self.refresh()
        entries = entries or []
        if error and self.loud and self.isVisible():
            ui.tell(self, paths.APP_NAME, str(error))
            return
        new = updates.available(self.store)
        if new and self.tray and self.told_version != new["version"]:
            self.told_version = new["version"]
            self.tray.showMessage("A new version is available", f"Stream Scheduler {new['version']}. Open the app "
                                                                "for the link.", QSystemTrayIcon.Information)
        streams = [e for e in entries if e["kind"] != "banner"]   # the banner has its own words (notify.py)
        made = [e for e in streams if e["status"] == "created" and not e.get("unsent")]
        unsent = [e for e in streams if e.get("unsent")]
        failed = [e for e in streams if e["status"] == "failed" and not e.get("waiting")]
        if self.tray and (made or failed or unsent or error):
            if unsent and not failed and not error:
                self.tray.showMessage("A change could not be sent", f"{unsent[0]['title']}: {unsent[0]['note']} The app "
                                                                    "tries again.", QSystemTrayIcon.Warning)
            elif failed or error:
                first = failed[0] if failed else None
                self.tray.showMessage("A stream could not be scheduled",
                                      f"{first['title']} ({first['destination_name']}): {first['note']}" if first
                                      else str(error), QSystemTrayIcon.Warning)
            else:
                text = f"{made[0]['title']} is scheduled on " + " and ".join(
                    sorted({KIND_NAMES.get(e['kind'], e['kind']) for e in made})) + "."
                video = next((e for e in made if e["kind"] == "youtube"), None)
                refused = video is not None and video.get("picture_ok") is False
                if refused:
                    text += " YouTube did not take its picture."
                picture = QPixmap() if video is None or refused else QPixmap(engine.picture_file(video.get("picture")))
                if picture.isNull():   # none, unreadable or refused by YouTube: the usual icon
                    self.tray.showMessage("Stream scheduled", text, QSystemTrayIcon.Information)
                else:
                    self.tray.showMessage("Stream scheduled", text,
                                          QIcon(picture.scaledToWidth(256, Qt.SmoothTransformation)), 10000)

    # ---- window and tray ----
    def open_unattended(self):
        """Settings → Unattended PC, and its guide (also from the installer's last page)."""
        if self.unattended_open:   # a second launch while the guide is open: show it, never a second one
            if self.unattended_wizard is not None:
                self.unattended_wizard.raise_()
                self.unattended_wizard.activateWindow()
            return
        self.unattended_open = True   # the welcome waits until this is closed
        try:
            self.open_window()
            self.show_page([p[0] for p in self.PAGES].index("settings"))
            if not winsetup.supported():
                ui.tell(self, "Unattended PC", "Running unattended is set up on Windows only.")
                return
            wizard = self.unattended_wizard = UnattendedWizard(self, self.store, self.vault)
            if wizard.exec():
                notes = wizard.destination["notes"]
                ui.tell(self, "Unattended PC", "Automatic sign-in is on. Restart the computer to try it: it should "
                                               "sign in and lock by itself." + ("\n\n" + "\n".join(notes) if notes else ""))
            self.refresh()
        finally:
            self.unattended_open = False
            self.unattended_wizard = None
            if self.welcome_pending:
                self.welcome_pending = False
                QTimer.singleShot(0, self.welcome)

    def showEvent(self, event):
        super().showEvent(event)
        if self.welcome_wanted:   # only once somebody can see the window; never over a hidden tray app
            self.welcome_wanted = False
            QTimer.singleShot(0, self.welcome)

    def welcome(self):
        if self.unattended_open:   # one dialog at a time: after the Unattended PC guide closes
            self.welcome_pending = True
            return
        if not should_welcome(self.store):
            return
        dialog = churchui.WelcomeDialog(self, self.store, self.connect_youtube)
        dialog.exec()
        self.refresh()

    def connect_youtube(self):
        self.pages[2].add(YouTubeWizard)

    def open_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.refresh()

    def quit(self):
        self.quitting = True
        QApplication.instance().quit()

    def closeEvent(self, event):
        if self.tray and self.store.settings.get("tray", True) and not self.quitting:
            event.ignore()
            self.hide()
            if not self.told_tray:
                self.told_tray = True
                self.tray.showMessage(paths.APP_NAME, "Still running here, so your streams are scheduled on time. "
                                                      "Right-click the icon to quit.", QSystemTrayIcon.Information)
        else:
            event.accept()
            self.quit()
