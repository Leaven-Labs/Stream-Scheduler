# Thumbnails in "Stream scheduled" alerts, and the welcome after the Unattended PC guide: design

Date: 2026-12-21. Status: approved by the user in conversation ("Let's roll with both").

## Intent

When a stream is scheduled, the person should see at a glance that it got the right picture, without
opening YouTube. Separately, the first start after updating must not stack the new welcome window on
top of the Unattended PC guide that the installer can open.

## Goals

1. Every "Stream scheduled" alert names the stream's picture and whether YouTube accepted it, and,
   where the channel allows a file, shows a small copy of it.
2. The tray's "Stream scheduled" pop-up uses the picture as its icon.
3. Started with `--unattended` (or told `unattended` by a second launch), the app shows the welcome
   only after the Unattended PC guide is closed.

## Non-goals

- Thumbnails in any other alert (failures, summary, OBS, banner).
- Fetching YouTube's own copy of the thumbnail.
- Changing which alerts are on by default ("Stream scheduled" stays off by default).
- Slack image upload (its incoming webhook cannot take a file).

## Approaches

| Option | Trade-off | Chosen |
|---|---|---|
| **Attach the app's own file, scaled down** | Works for private streams and at once; "accepted" comes from YouTube's answer | Yes |
| Show YouTube's copy by its web address | Proves YouTube's copy, but appears minutes later, fails for private streams, needs a public address | No |

## The design

### The picture line

`Picture: <why> ✓ set on YouTube`, or `Picture: <why> ✗ YouTube refused it: <reason>`, or, for a
stream with no picture, `Picture: YouTube's own picture`. `<why>` is the reason `engine.picture_for`
gave when the stream was created ("Advent picture", "Chosen for this stream", "The schedule's own").

The created entry records `picture_why` (str) and `picture_ok` (True when YouTube accepted the
thumbnail, False when it refused, None when no picture was sent).

### The small copy

A JPEG at most 320 px wide (aspect kept), made with Qt's `QImage` (imported lazily, as in
`pictures.problem`). If the file cannot be read, the alert goes without it; the line still says which
picture it was.

### Per channel

| Channel | Gets |
|---|---|
| Email | the line, and the JPEG shown inside the message (inline image) |
| Discord | the line, and the JPEG as an embed image (multipart upload with `payload_json`) |
| Pushover | the line, and the JPEG as the notification's image (`attachment`, multipart) |
| Slack | the line only |
| Tray pop-up | the line's text is not needed; the icon is the picture (`QIcon(QPixmap)`), else the usual icon |

Failure to attach must never stop the alert: if a multipart send is refused, send the plain message
once more without the image.

### Welcome after the Unattended PC guide

`MainWindow` gains a flag: while the Unattended PC guide is open (from `--unattended` or the running
copy hearing `unattended`), a pending welcome waits; when the guide closes, the welcome shows if it
is still due.

## Left to the builder

Module placement of the multipart helper (expected in `net.py`), exact wording within the app's
voice, test layout.
