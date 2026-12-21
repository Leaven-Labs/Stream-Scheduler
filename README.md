<p align="center"><img src="assets/icon.svg" width="96" alt=""></p>
<h1 align="center">Stream Scheduler</h1>
<p align="center">Schedules your weekly live streams on <b>YouTube</b> by itself, with the date of each<br>
stream already in the title, shows the coming stream on your website, and tells you when one needs you.</p>

> **Not yet confirmed outside the automated tests:** OBS checks, alerts, Unattended PC on Windows, WordPress,
> webhooks, the seasonal channel banner and the Docker image. Try each one once before you rely on it, and please
> [report what you find](https://github.com/Leaven-Labs/Stream-Scheduler/issues). YouTube scheduling, the Wix
> website update and church year thumbnails are confirmed on a real channel and site.

![Upcoming streams](docs/upcoming-dark.png)

## What it does

- **Schedules that repeat.** "Every Sunday at 8:00 AM, created the Saturday before at 9:00 AM." Choose
  for each schedule which of your destinations it goes to.
- **Titles that fill in the date.** `Sunday Service - {date}` becomes *Sunday Service - March 7,
  2027* for that Sunday's stream. Also `{weekday}`, `{month}`, `{day}`, `{year}` and `{time}`, in the
  title and the description, with a choice of date formats.
- **One-time streams and series.** A schedule can be for a single date, such as Christmas Eve, or
  have a first and a last date, such as Wednesdays in Lent. `{series}`, `{number}` and `{nth}` write
  "Lent, week 2" by themselves. *Copy* makes a new schedule from an existing one, such as next
  year's Thanksgiving Eve service.
- **Change one stream.** Give a single date another title, description, start time or thumbnail, a
  note (`{note}`), or skip it, without touching the schedule. If the stream already exists, it is
  changed on YouTube and the website. *Cancel* deletes a stream from YouTube.
- **Thumbnails and YouTube settings.** A thumbnail per schedule; who can watch, playlist, category,
  delay, stream key, and starting and ending automatically with OBS per channel; who can watch, the
  playlist, and starting and ending automatically per schedule too.
- **Preview before it is sent.** *Preview what is sent* shows the title, description, time and every
  setting of the next streams, without sending anything.
- **Alerts.** Be told by email, Discord, Slack or Pushover when a stream could not be scheduled or a
  sign-in stopped working, with an optional weekly summary of what is in place. When you choose to be
  told each time a stream is scheduled, the alert names its picture, says whether YouTube took it, and
  shows a small copy (email, Discord, Pushover).
- **Check and repair.** *Check now* sees whether every scheduled stream is still on YouTube and still
  shown on the website, and puts back what is missing. *Update now* sends one stream again.
- **Your website follows along.** After a stream is created on YouTube, a page of your Wix or
  WordPress site is pointed at it, or a web address of your choice is told (a webhook, for Zapier,
  Make and others).
- **OBS checked before each service.** Connect OBS Studio (28 or newer), on this computer or a second
  streaming PC on the same network, and choose it in a schedule. By default 55 and 20 minutes before
  each stream, the app sees whether OBS is open and set to the stream key the YouTube stream is bound
  to, and alerts you if not (and again when it is fixed). *Check OBS* on a stream, or *Check now*,
  looks at once. On the computer where the app runs, it can also **open OBS** an hour before (with
  the profile and scene collection you choose) if OBS is not open yet. The app never goes live, closes
  OBS or changes a setting in it.
- **Unattended PC (Windows, optional, off by default).** Automatic sign-in for a standard account made
  for streaming, the screen locked right after it, and the computer woken from sleep before streams, so
  the app and OBS get ready with nobody there. A guide explains what it changes and its risks first:
  see [SECURITY.md](SECURITY.md#unattended-pc-windows).
- **Church year pictures.** Choose your church's calendar (Lutheran three-year or one-year, Roman
  Catholic, Anglican / Episcopal, Methodist, Presbyterian / Reformed or Orthodox), then give each season
  and feast day a picture of your own. Each stream gets the picture of its service date, and `{season}`
  and `{feast}` can be used in titles. If you like, the channel banner changes with the season too, and
  the old one is put back when you switch it off.
- **Guided setup.** A step-by-step guide for every destination and every kind of alert explains what
  to click on the other side, and what each step means for your account's safety.
- **Backup and new versions.** Save everything but the sign-ins to one file and restore it, also on
  another computer. The app says when a newer version is out.
- **Sign-ins kept in the system keychain**, never in a file. See [SECURITY.md](SECURITY.md).
- **Runs quietly.** Stays in the tray, can start at login, and catches up on what it missed while the
  computer was off. Light and dark themes, in the look of the website; the small animations can be
  switched off in Settings.

| | |
|---|---|
| ![A schedule](docs/schedule-light.png) | ![The Wix guide](docs/wizard-wix-dark.png) |

## Install

Download from the **[Releases](../../releases)** page:

| Your computer | Download |
|---|---|
| Windows 10 or 11 (64-bit) | `Stream-Scheduler-Windows-Setup.exe` |
| Mac with Apple silicon (M1 or newer) | `Stream-Scheduler-macOS.zip` |
| Linux, 64-bit (Ubuntu 22.04 or newer) | `Stream-Scheduler-Linux-x86_64.tar.gz` |

**Windows.** Run **Stream-Scheduler-Windows-Setup.exe**. It installs for you alone, without an
administrator prompt, and can start the app each time you sign in to Windows. It isn't code-signed yet,
so if Windows says *"Windows protected your PC"*, click **More info** → **Run anyway**. To update, run
the newer Setup: your destinations, schedules and sign-ins are kept.

**Mac.** Unzip and drag **Stream Scheduler** to **Applications**. It isn't signed with an Apple
developer ID yet: the first time, click **Done**, open **System Settings → Privacy & Security**, and
click **Open Anyway** next to Stream Scheduler.

**Linux.** Unpack and run `Stream Scheduler/Stream Scheduler`.

**Docker, Unraid or another home server.** Run it on your server, all the time, and use it in a web
browser: see **[docker/README.md](docker/README.md)** (there is an Unraid template).

Or run it from source with [Python](https://www.python.org/downloads/) 3.10 or newer:

```bash
git clone https://github.com/Leaven-Labs/Stream-Scheduler.git
```

```bash
cd Stream-Scheduler
```

```bash
pip install -r requirements.txt
```

```bash
python app.py
```

Then: **Destinations** → *Add YouTube* and, if you like, *Add a website* (10 to 15 minutes each, once),
**Schedules** → *New schedule*, and **Alerts** to be told when something needs you.

## How the automatic part works

The streams are created **by your computer**, at the time the schedule says, through the platforms'
official APIs. There is no server of ours. So the app has to run at that time:

- leave it open, or closed to the tray (the default), and switch on **Settings → Start when I log in**; or
- run it in a container on a server that is always on ([docker/README.md](docker/README.md)); or
- have your system's task scheduler run the program with `--run` (from source: `python app.py --run`), which creates what is due and exits.

If the computer was off, the app creates the missed streams the next time it runs, as long as the
stream is still more than 10 minutes away. A stream it has created is not created again, also when a later change to
it fails.

## Good to know about the platforms

- **YouTube.** You create your own free Google Cloud project (the guide shows how). Set it to *In
  production*, or Google ends the sign-in every 7 days. Choose a stream key in the guide and your
  encoder keeps the same key every week. Live streaming must be enabled on the channel.
- **Wix.** Wix has no way for an outside app to edit an element on a page. The guide has you connect
  the page's YouTube element to a small CMS collection once (Wix's own Video Player cannot show a
  stream that has not started); the app then only changes the link in that
  collection, which is live at once. The schedule must also send to YouTube. When several streams are created
  ahead, the page shows the next one, until two hours after its start or 15 minutes before the one after it,
  whichever is sooner (WordPress too). Publishing the whole site
  after each update is an option, off by default, because it also publishes any unfinished edits.
- **WordPress.** The guide has you put a *synced pattern* on your page once and make an application
  password; the app then replaces what is in that pattern with the new YouTube video. Needs
  WordPress 5.6 or newer on https. Not yet confirmed on a live site.
- **Other websites (webhook).** The app sends each new stream's title, time and link as JSON to a web
  address, where an automation service (Zapier, Make) can update Squarespace or anything else.
  Squarespace itself offers no way for an app to change a page.
- **OBS.** Switch on Tools → WebSocket Server Settings in OBS (28 or newer) and keep authentication
  on. The key check needs OBS to use a stream key: if OBS is signed in to YouTube with *Connect
  account*, the app says the key could not be checked. For OBS on another computer, Windows must let OBS use the private network (its firewall asks
  once). The connection is not encrypted: keep it on your own network and never forward port 4455.
- **Thumbnails.** YouTube accepts custom thumbnails only from channels verified by phone
  (youtube.com/verify): JPG or PNG, at most 2 MB.
- **Alerts** are sent by this app from your computer, so they cannot tell you that the computer is
  off. The weekly summary is the check for that: no summary means the app is not running.
- **Facebook is switched off.** Facebook no longer lets an app like this one schedule a live video the
  way its Live Producer does: it refuses the scheduled-live request and the Page's persistent stream
  key. The app could only create an event with a one-off stream key, which does not suit volunteers.
  The code is kept (`facebook.py`) in case Meta opens this up again.

## Where your files are

| | |
|---|---|
| The program (Windows installer) | `%LOCALAPPDATA%\Programs\Stream Scheduler`, replaced by each update |
| Settings, schedules, history | Windows `%APPDATA%\Stream Scheduler` · Mac `~/Library/Application Support/Stream Scheduler` · Linux `~/.config/stream-scheduler` |
| Tokens, client secrets, webhook addresses, the mail password | Windows Credential Manager · macOS Keychain · Linux Secret Service (GNOME Keyring, KWallet) |
| The log | the folder `logs` in the settings folder; it holds no titles or sign-ins |
| A backup | wherever you save it (Settings → Save a backup); it holds no sign-ins |

## Not in this version

Code signing; installers for Mac and Linux; running before anyone has signed in to the computer
(use automatic sign-in, Settings → Unattended PC);
Facebook; a guide for Squarespace (use the webhook); other streaming platforms.

## For developers

Python and Qt (PySide6), standard library for HTTPS.

| File | What it holds |
|---|---|
| `app.py` | the start: the window, `--tray`, `--run`, `--quit`, `--uitest` |
| `tools/build.py`, `tools/installer.iss` | the downloads; the Windows installer (Inno Setup) |
| `engine.py` | which streams are coming, and creating the ones that are due |
| `recurrence.py`, `titles.py` | when streams are; filling `{date}` into titles |
| `youtube.py`, `wix.py`, `wordpress.py`, `webhook.py`, `net.py` | the platforms' APIs (`facebook.py` is kept but switched off) |
| `winsetup.py` | Windows: Unattended PC (the lock and wake tasks, automatic sign-in, the part that runs as administrator) |
| `obs.py`, `obslaunch.py` | OBS's remote control (obs-websocket 5): a small WebSocket client, read-only requests; finding and opening OBS on this computer |
| `notify.py`, `updates.py` | alerts by email, Discord, Slack and Pushover; the look for a newer version |
| `vault.py`, `store.py` | secrets in the keychain; everything else in `config.json` |
| `applog.py` | the log, and what *Copy diagnostics* copies |
| `ui.py`, `mainwindow.py`, `dialogs.py`, `wizards.py` | the look, the pages, the dialogs, the setup guides |
| `Dockerfile`, `docker/` | the container: its start, the Unraid template ([docker/README.md](docker/README.md)) |

```bash
python -m unittest discover tests
```

```bash
python app.py --uitest
```

```bash
python tools/screenshots.py
```

To build the program for your own system (the Release workflow does this for all three and publishes
them):

```bash
pip install -r requirements-build.txt
```

```bash
python tools/build.py
```

To publish a version: set it in `paths.py`, describe it in `CHANGELOG.md` and `.github/RELEASE_NOTES.md`, and run
the Release workflow with the tag `v` + that version. It publishes the downloads and the Docker image.

## Security, license and credits

To report any other problem, open an [issue](../../issues) and paste what **Settings → Copy diagnostics** gives.

To report a security problem, please don't open a public issue: see [SECURITY.md](SECURITY.md).

Free software under the [MIT License](https://github.com/Leaven-Labs/Stream-Scheduler/blob/main/LICENSE): anyone may use, copy, change and share it, as long as the
copyright notice and license are kept with it.

Copyright (c) 2026 Aaron Steger. Published by [Leaven Labs](https://www.leavenlabs.org/). The app's
About box (Settings → About) shows the author, publisher, version and license.

YouTube and Facebook are trademarks of their owners; this app is not affiliated with or endorsed by
Google, Meta or Wix.
