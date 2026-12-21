"""The log: a small text file of what the app did and what went wrong, for finding out about a problem.

It is in the data folder (logs/stream-scheduler.log, at most four files of half a megabyte) and is never sent
anywhere. It names streams by their date, not their title. Every line goes through clean(), which takes
out what must not be in a file people share: keys, tokens, mail addresses, the rest of a web address
after its host (a webhook's address is its key), and the user's own folder name.
"""
import logging
import logging.handlers
import os
import platform
import re
import sys
import threading

import paths

LOG = logging.getLogger("stream_scheduler")
LOG.addHandler(logging.NullHandler())   # until start(), nothing is written anywhere
LOG.propagate = False
SIZE, KEEP = 512 * 1024, 3
TAIL = 200   # lines of the log in the diagnostics

_handler = None
_old_hook = _old_thread_hook = None

_HIDE = [
    (re.compile(r"\b(https?|wss?)://(?:[^/\s@\"'<>]*@)?([^/\s\"'<>?#]+)[^\s\"'<>]*"), r"\1://\2/..."),
    (re.compile(r"\b(Bearer|Basic)\s+[^\s\"',}]+", re.I), r"\1 <hidden>"),
    (re.compile(r"ya29\.[\w.-]+|\b1//[\w-]+|GOCSPX-[\w-]+|AIza[\w-]+|[\w-]+\.apps\.googleusercontent\.com"), "<hidden>"),
    (re.compile(r"\b(client_secret|refresh_token|access_token|api_key|app_password|password|token|code)"
                r"([\"']?\s*[=:]\s*[\"']?)[^\s\"'&,}]+", re.I), r"\1\2<hidden>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<mail address>"),
]


def clean(text):
    """The text without anything secret or personal that is known to turn up in error messages."""
    for pattern, instead in _HIDE:
        text = pattern.sub(instead, text)
    home = os.path.expanduser("~")
    if len(home) > 1:
        for shape in (home.replace("\\", "\\\\"), home):   # a traceback may show it with doubled backslashes
            text = text.replace(shape, "~")
    return text


class _Clean(logging.Formatter):
    def format(self, record):
        return clean(super().format(record))


def folder(data_dir=None):
    return os.path.join(data_dir or paths.data_dir(), "logs")


def start(data_dir=None):
    """Begin writing the log. Returns the file's path, or "" when it cannot be written (the app goes on)."""
    global _handler, _old_hook, _old_thread_hook
    stop()
    path = os.path.join(folder(data_dir), "stream-scheduler.log")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _handler = logging.handlers.RotatingFileHandler(path, maxBytes=SIZE, backupCount=KEEP, encoding="utf-8")
    except OSError:
        return ""
    _handler.setFormatter(_Clean("%(asctime)s %(levelname)-7s %(message)s"))
    LOG.addHandler(_handler)
    LOG.setLevel(logging.INFO)
    _old_hook, sys.excepthook = sys.excepthook, _crashed
    _old_thread_hook, threading.excepthook = threading.excepthook, _thread_crashed
    LOG.info("%s %s started on %s, Python %s", paths.APP_NAME, paths.VERSION, platform.platform(),
             platform.python_version())
    return path


def stop():
    """Close the file (Windows cannot delete or replace an open one)."""
    global _handler
    if _handler is None:
        return
    LOG.removeHandler(_handler)
    _handler.close()
    _handler = None
    sys.excepthook, threading.excepthook = _old_hook, _old_thread_hook


def _crashed(kind, exc, trace):
    LOG.critical("Unexpected error", exc_info=(kind, exc, trace))
    _old_hook(kind, exc, trace)


def _thread_crashed(args):
    LOG.critical("Unexpected error on a thread", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    _old_thread_hook(args)


def _tail():
    if _handler is None:
        return "(no log is being written)"
    try:
        with open(_handler.baseFilename, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-TAIL:]).rstrip()
    except OSError as exc:
        return f"(the log could not be read: {type(exc).__name__})"


def diagnostics(store):
    """What helps to find a problem, to paste into a report: versions, how many of what, and the end of the
    log. No names, titles, addresses or sign-ins."""
    kinds = {}
    for d in store.destinations + store.encoders:
        kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    on = sum(1 for s in store.schedules if s.get("enabled", True))
    return clean("\n".join([
        f"{paths.APP_NAME} {paths.VERSION}" + ("" if getattr(sys, "frozen", False) else " (from source)"),
        f"System: {platform.platform()}, Python {platform.python_version()}",
        "Destinations: " + (", ".join(f"{k}: {n}" for k, n in sorted(kinds.items())) or "none"),
        f"Schedules: {len(store.schedules)} ({on} on), history: {len(store.history)}",
        "Alerts: " + (", ".join(sorted((store.data.get("notify") or {}).get("channels") or {})) or "none"),
        "", f"The last {TAIL} lines of the log:", _tail()]))
