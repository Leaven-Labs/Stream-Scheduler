"""The app's saved data: one JSON file (config.json) with settings, destinations, encoders, schedules and
history.

No secrets are written here. A destination holds only what is safe to read (its name, the channel or
Page id, the OAuth client id); its tokens are in the system keychain (vault.py), found by its id.
"""
import copy
import json
import os
import secrets
import threading
from datetime import datetime

import applog
import paths
import pictures

DEFAULT_SETTINGS = {"theme": "auto", "clock": "12", "tray": True, "autostart": False, "update_check": True, "motion": True,
                    "church_year": {"tradition": "", "orthodox_calendar": "new", "thumbnails": {}, "banners": {},
                                    "banner_everyday": "", "banner_channels": []}}
HISTORY_LIMIT = 500


def new_id():
    return secrets.token_hex(6)


class Store:
    def __init__(self, path=None):
        self.path = path or os.path.join(paths.data_dir(), "config.json")
        self.lock = threading.RLock()
        self.data = {}
        self.recovered = ""   # "copy" or "empty" when the settings file was damaged at this start
        self.load()

    def load(self):
        with self.lock:
            try:
                self.data = self._read(self.path)
            except FileNotFoundError:
                self.data = self._whole({}, self.path)
            except ValueError as exc:   # damaged, for example by a power cut
                self._recover(exc)

    def _read(self, path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        try:
            return self._whole(data, path)
        except (AttributeError, TypeError):   # a part of it has another shape
            raise ValueError(f"{path} is not a settings file") from None

    def _recover(self, why):
        """Set the damaged file aside and go on with the copy that save() keeps, or else with nothing."""
        aside = f"{self.path}.damaged-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        os.replace(self.path, aside)
        try:
            self.data, self.recovered = self._read(self.path + ".bak"), "copy"
        except (OSError, ValueError):
            self.data, self.recovered = self._whole({}, self.path), "empty"
        applog.LOG.error("The settings file was damaged (%s); went on with: %s", why, self.recovered)
        self.save()

    def recovery_text(self):
        """What to tell the user after a start with a damaged settings file ("" when all was well)."""
        if not self.recovered:
            return ""
        return ("The settings file was damaged, for example by a power cut. " + (
            "The app went on with its own copy, so your schedules and destinations are here. Look at the Upcoming "
            "page to see that all is right." if self.recovered == "copy" else
            "There was no good copy, so the app starts empty. If you have a backup, use Settings \u2192 Restore. "
            "Streams that are already on YouTube stay there; without a backup the app does not know about them.")
            + "\n\nThe damaged file was kept in the settings folder.")

    @staticmethod
    def _whole(data, where):
        """The data with every part present, or ValueError when it is not this app's data."""
        if not isinstance(data, dict) or not all(isinstance(data.get(k, []), list)
                                                 for k in ("destinations", "encoders", "schedules", "history")):
            raise ValueError(f"{where} is not a settings file")
        data.setdefault("version", 1)
        saved = data.get("settings") or {}
        data["settings"] = {**copy.deepcopy(DEFAULT_SETTINGS), **saved}
        church = saved.get("church_year")
        data["settings"]["church_year"] = {**copy.deepcopy(DEFAULT_SETTINGS["church_year"]),
                                           **(church if isinstance(church, dict) else {})}
        for key in ("destinations", "encoders", "schedules", "history"):
            data.setdefault(key, [])
        return data

    def backup(self, path):
        """Write everything to a file of the user's choice. No secret is in it: sign-ins stay in the keychain."""
        with self.lock:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"backup_of": paths.APP_NAME, "app_version": paths.VERSION,
                           "made": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "data": self.data,
                           "pictures": pictures.pack(self.data["settings"])},
                          fh, indent=2, ensure_ascii=False)

    def restore(self, path):
        """Replace everything with a backup file's content. Raises ValueError for a file that is not one.
        Returns the slot ids whose picture is missing from the backup."""
        with open(path, encoding="utf-8") as fh:
            try:
                saved = json.load(fh)
            except ValueError:
                raise ValueError("This file is not a Stream Scheduler backup.") from None
        if not isinstance(saved, dict) or saved.get("backup_of") != paths.APP_NAME:
            raise ValueError("This file is not a Stream Scheduler backup.")
        with self.lock:
            data = self._whole(saved.get("data"), "The backup")
            packed = saved.get("pictures")
            pictures.unpack(packed if isinstance(packed, dict) else {})
            self.data = data
            self.save()
            return pictures.missing(self.data["settings"])

    def save(self):
        """Write to a new file, then swap it in: a crash never leaves half a file. The same again as a copy,
        for a start that finds the file damaged all the same (_recover)."""
        with self.lock:
            text = json.dumps(self.data, indent=2, ensure_ascii=False)
            for path in (self.path, self.path + ".bak"):
                tmp = path + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(text)
                    fh.flush()
                    os.fsync(fh.fileno())   # on the disk before the swap: a power cut must not leave it empty
                os.replace(tmp, path)

    settings = property(lambda self: self.data["settings"])
    destinations = property(lambda self: self.data["destinations"])
    encoders = property(lambda self: self.data["encoders"])   # OBS on this or another computer (obs.py)
    schedules = property(lambda self: self.data["schedules"])
    history = property(lambda self: self.data["history"])

    def destination(self, dest_id):
        return next((d for d in self.destinations if d["id"] == dest_id), None)

    def encoder(self, encoder_id):
        return next((e for e in self.encoders if e["id"] == encoder_id), None)

    def schedule(self, schedule_id):
        return next((s for s in self.schedules if s["id"] == schedule_id), None)

    def entry(self, schedule_id, date_key, dest_id):
        """The history line of one stream (a schedule's date) at one destination, or None."""
        for e in self.history:
            if (e["schedule_id"], e["date"], e["destination_id"]) == (schedule_id, date_key, dest_id):
                return e
        return None

    def put_entry(self, entry):
        with self.lock:
            old = self.entry(entry["schedule_id"], entry["date"], entry["destination_id"])
            if old is not None:
                self.history.remove(old)
            self.history.insert(0, entry)
            del self.history[HISTORY_LIMIT:]
            self.save()
