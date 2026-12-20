# Alert Thumbnails Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** "Stream scheduled" alerts name and show the stream's picture; the welcome waits for the Unattended PC guide.

**Architecture:** The created entry records why its picture was chosen and whether YouTube took it; `pictures.preview_jpeg` makes a small JPEG; `notify.send_one` gains an optional image and each channel attaches it its own way (multipart via a new `net.request` option); the tray uses the picture as its icon; `MainWindow` holds the welcome while the Unattended PC guide is open.

**Tech Stack:** Python 3, PySide6-Essentials, standard library; `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-21-alert-thumbnails-design.md`

## Global Constraints

- No new dependency. Qt imported lazily outside window code (as `pictures.problem` does).
- Small copy: JPEG, at most 320 px wide, aspect kept.
- Picture line exactly: `Picture: <why> ✓ set on YouTube` / `Picture: <why> ✗ YouTube refused it: <reason>` / `Picture: YouTube's own picture`.
- An image that cannot be made or is refused never stops the alert: the plain message is still sent (once more without the image if a multipart send was refused).
- Only "Stream scheduled" alerts change. Defaults unchanged.
- Tests: `QT_QPA_PLATFORM=offscreen python -m unittest discover tests` and `QT_QPA_PLATFORM=offscreen python app.py --uitest` pass at the end of each task.

## Review Focus

1. A picture file deleted between scheduling and the alert: alert sent with the line, no image, no error. Test in Task 1.
2. Discord or Pushover refusing the multipart upload (e.g. 413): the plain message still arrives. Test in Task 2.
3. Email with a thumbnail: still has the plain-text part (clients without HTML). Test in Task 2.
4. Older history entries without `picture_why`/`picture_ok`: the alert works and says nothing wrong. Test in Task 2.
5. A second launch with `--unattended` while the app runs and the welcome is due: guide first, then welcome, never both at once. Test in Task 3.

---

### Task 1: Record the picture outcome and make the small copy

**Files:** Modify `engine.py` (`create`), `youtube.py` (`dress` reports thumbnail success), `pictures.py`; Test `tests/test_core.py`, `tests/test_pictures.py`.

**Interfaces — Produces:**
- Created YouTube entries gain `picture_why: str` (the `why` of `engine.picture_for` for the stream, carried on the upcoming item as `picture_why`) and `picture_ok: bool | None` (True accepted, False refused, None no picture sent). `refresh_pictures` updates both on a re-send.
- `engine.picture_file(recorded: str) -> str` — the absolute path of an entry's recorded picture (a bare name → `pictures.path(name)`; a path → itself; "" → "").
- `pictures.preview_jpeg(path: str, width: int = 320) -> bytes | None` — None when the file is missing or unreadable.

- [ ] Step 1: failing tests — created entry with a season picture has `picture_why == "Advent picture"`, `picture_ok is True`; with the thumbnails/set route answering 403, `picture_ok is False` and the stream is still created; no picture → `picture_ok is None`, `picture_why == "YouTube's own picture"`; `preview_jpeg` of a 1280×720 PNG returns JPEG bytes (starts `b"\xff\xd8"`) whose decoded width is 320 and height 180; of a missing file returns None; `picture_file` round-trips a name and a path.
- [ ] Step 2: run, see them fail.
- [ ] Step 3: implement.
- [ ] Step 4: run the full suite and uitest — pass.
- [ ] Step 5: commit "Remember which picture a stream got and whether YouTube took it".

### Task 2: The picture in "Stream scheduled" alerts

**Files:** Modify `net.py` (multipart), `notify.py` (`send_one`, `send`, `report_entries`); Test `tests/test_more.py`.

**Interfaces — Consumes:** Task 1. **Produces:**
- `net.request(..., files=None)` — `files: list[tuple[field, filename, bytes, content_type]]` with optional `form` fields sent as multipart/form-data.
- `notify.send_one(channel, config, vault, title, text, url="", urgent=False, image: bytes | None = None)`; `notify.send(..., image=None)` passes it on.
- `notify.picture_line(entry) -> str` per the Global Constraints (reason = the thumbnail part of the entry's note, or "unknown reason").
- Email: `multipart/alternative` with plain text and an HTML part showing the inline image (`cid`). Discord: `payload_json` + `files[0]` named `thumbnail.jpg`, embed `image.url = "attachment://thumbnail.jpg"`. Pushover: form fields + `attachment`. Slack: line only. On a refused multipart send (status ≥ 400), send once more without the image.

- [ ] Step 1: failing tests — "Stream scheduled" text contains the picture line for ok / refused / none / an old entry without the keys (old entry: no "Picture:" line at all); Discord call is multipart with `attachment://thumbnail.jpg`; Pushover form has `attachment`; Slack body has the line and no image; email has a text/plain part and an inline image/jpeg; Discord answering 413 to the multipart → a second plain JSON send happens and the alert counts as sent; deleted picture file → alert sent without image.
- [ ] Step 2: run, see them fail.
- [ ] Step 3: implement.
- [ ] Step 4: full suite and uitest — pass.
- [ ] Step 5: commit "Stream scheduled alerts show the stream's picture".

### Task 3: Tray icon and the welcome after the Unattended PC guide

**Files:** Modify `mainwindow.py` (`worked`, `open_unattended`, `welcome` / `showEvent`); Test `tests/test_churchui.py`.

**Interfaces — Consumes:** `engine.picture_file`, `pictures.preview_jpeg` or `QPixmap(path)`. **Produces:**
- Tray "Stream scheduled" pop-up: `showMessage(title, text, QIcon(QPixmap(picture)), 10000)` when the first made entry's picture loads, else the current call.
- `MainWindow.unattended_open: bool` — True while `open_unattended`'s guide runs; `welcome()` called while it is True sets a pending flag instead; when the guide closes, a pending welcome is shown (if `should_welcome`).

- [ ] Step 1: failing tests — with `WelcomeDialog.exec` and `UnattendedWizard` mocked, calling `open_unattended` on a window whose welcome is due shows the guide first and the welcome after it (order recorded), never overlapping; a tray message for a made entry with a picture is called with a QIcon (mock `self.tray`).
- [ ] Step 2: run, see them fail.
- [ ] Step 3: implement.
- [ ] Step 4: full suite and uitest — pass.
- [ ] Step 5: commit "Tray shows the stream's picture; the welcome waits for the Unattended PC guide".
