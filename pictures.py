"""The user's season and feast pictures, kept in the app's own folder so they survive the original
file moving, and travel inside backups."""
import base64
import hashlib
import os
import re

import paths
import youtube

BANNER_LIMIT = 6 * 1024 * 1024
BANNER_MIN = (2048, 1152)
_NAME = re.compile(r"^[0-9a-f]{64}\.(png|jpg)$")


def folder():
    path = os.path.join(paths.data_dir(), "pictures")
    os.makedirs(path, exist_ok=True)
    return path


def add(path):
    """Copy a picture into the folder as <sha256>.<ext>; the same bytes always give the same name."""
    with open(path, "rb") as fh:
        content = fh.read()
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    ext = "jpg" if ext == "jpeg" else ext
    name = f"{hashlib.sha256(content).hexdigest()}.{ext}"
    target = os.path.join(folder(), name)
    if not os.path.isfile(target):
        with open(target, "wb") as fh:
            fh.write(content)
    return name


def path(name):
    return os.path.join(folder(), name) if name else ""


def exists(name):
    return bool(name) and os.path.isfile(path(name))


def problem(file, kind):
    """Why a file cannot be used as a thumbnail or banner, as a sentence ("" when it can)."""
    if kind == "thumbnail":
        return youtube.thumbnail_problem(file)
    if os.path.splitext(file)[1].lower() not in (".jpg", ".jpeg", ".png"):
        return "A banner must be a JPG or PNG picture."
    if not os.path.isfile(file):
        return f"The banner picture is not there any more: {file}"
    if os.path.getsize(file) > BANNER_LIMIT:
        return "The banner picture is larger than 6 MB, the most YouTube accepts."
    from PySide6.QtGui import QImageReader   # lazily: the headless run never loads QtGui
    size = QImageReader(file).size()
    w, h = size.width(), size.height()
    if w <= 0 or h <= 0:
        return "This banner picture could not be read."
    if w < BANNER_MIN[0] or h < BANNER_MIN[1]:
        return f"The banner must be at least {BANNER_MIN[0]} × {BANNER_MIN[1]} pixels; this one is {w} × {h}."
    if abs(w / h - 16 / 9) > 0.01:
        return f"The banner must be 16:9, such as 2560 × 1440; this one is {w} × {h}."
    return ""


def preview_jpeg(path, width=320):
    """A small JPEG copy of a picture, at most `width` pixels wide with its proportions kept; None when the
    file is missing or cannot be read."""
    try:
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt   # lazily, like problem()
        from PySide6.QtGui import QImage, QPainter
        image = QImage(path)
        if image.isNull():
            return None
        if image.width() > width:
            image = image.scaledToWidth(width, Qt.SmoothTransformation)
        flat = QImage(image.size(), QImage.Format_RGB32)   # transparent areas become white, not black
        flat.fill(Qt.white)
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        image = flat
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        ok = image.save(buffer, "JPEG", 85)
        buffer.close()
        return bytes(data) if ok else None
    except Exception:
        return None


def _slots(settings):
    """(slot id, file name) for every picture the church year settings use."""
    church = settings.get("church_year") or {}
    for slot, name in (church.get("thumbnails") or {}).items():
        yield slot, name
    for slot, name in (church.get("banners") or {}).items():
        yield slot, name
    yield "everyday", church.get("banner_everyday") or ""


def used(settings):
    return {name for _, name in _slots(settings) if name}


def missing(settings):
    """Slot ids whose picture file is not in the folder."""
    found = []
    for slot, name in _slots(settings):
        if name and not exists(name) and slot not in found:
            found.append(slot)
    return found


def tidy(settings):
    """Delete pictures nothing uses. Only files named like ours are touched."""
    keep = used(settings)
    for name in os.listdir(folder()):
        if _NAME.match(name) and name not in keep:
            try:
                os.remove(os.path.join(folder(), name))
            except OSError:
                pass


def pack(settings):
    """Every used picture that exists, as name -> base64, for a backup."""
    out = {}
    for name in sorted(used(settings)):
        if exists(name):
            with open(path(name), "rb") as fh:
                out[name] = base64.b64encode(fh.read()).decode("ascii")
    return out


def unpack(data):
    """Write a backup's pictures back; names that are not ours are skipped."""
    for name, text in (data or {}).items():
        if not isinstance(name, str) or not _NAME.match(name) or not isinstance(text, str):
            continue
        try:
            raw = base64.b64decode(text)
        except ValueError:
            continue
        with open(path(name), "wb") as fh:
            fh.write(raw)
