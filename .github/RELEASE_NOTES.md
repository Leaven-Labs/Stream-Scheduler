Stream Scheduler schedules your YouTube live streams by itself, with the date of each stream in the title,
shows the coming stream on your website, and tells you when one needs you.

> **Not yet confirmed outside the automated tests:** OBS checks, alerts, Unattended PC on Windows, WordPress,
> webhooks, the seasonal channel banner and the Docker image. Try each one once before you rely on it, and please
> [report what you find](https://github.com/Leaven-Labs/Stream-Scheduler/issues). YouTube scheduling, the Wix
> website update and church year thumbnails are confirmed on a real channel and site.

## New in 0.1.0

The first version that is not an alpha.

**Fixed**

- **A failed change could create a second stream.** When *Update now* or an edit did not reach YouTube, the
  app forgot the stream it had made and later created another. It now keeps it, tells you the change was
  not sent, and sends it again every 15 minutes.
- **The website could show the wrong stream.** With two streams created ahead, such as two services on one
  Sunday, a Wix or WordPress page showed the one created last, and *Check now* swapped them. It now shows
  the next one, and changes to the one after it two hours after the start, or 15 minutes before the next
  stream when that is sooner. Webhooks are still told about every stream at once.
- **A damaged settings file stopped the app from starting.** The app now keeps a copy, goes on with it, and
  tells you.
- **An edit made while the app was checking could be lost.** It is now sent right after the check.
- **Preview** showed the schedule's own start time (UTC) for a stream moved to another time.
- **The app could crash as it closed.** Nothing was lost, but the system could report it.

**New**

- **A log and *Copy diagnostics*** (Settings → When something goes wrong), for a problem report. The log stays
  on your computer, and leaves out titles, sign-ins and mail addresses.
- **The Docker image** is published with every release. It had stayed at 0.0.8.

Earlier versions: [CHANGELOG.md](https://github.com/Leaven-Labs/Stream-Scheduler/blob/main/CHANGELOG.md).

**Updating:** download and run the new version (on Windows, the new Setup). Your destinations, schedules and
sign-ins are kept. To be safe, use **Settings → Save a backup** first.

## Download

| Your computer | File |
|---|---|
| Windows 10 or 11 (64-bit) | `Stream-Scheduler-Windows-Setup.exe` |
| Mac with Apple silicon (M1 or newer) | `Stream-Scheduler-macOS.zip` |
| Linux, 64-bit (Ubuntu 22.04 or newer) | `Stream-Scheduler-Linux-x86_64.tar.gz` |

**Windows.** Run **Stream-Scheduler-Windows-Setup.exe**. It installs for you alone, without an
administrator prompt, and can start the app each time you sign in to Windows. It isn't code-signed yet,
so if Windows says *"Windows protected your PC"*, click **More info** → **Run anyway**. To update, run
the newer Setup: your destinations, schedules and sign-ins are kept.

**Mac.** Unzip and drag **Stream Scheduler** to **Applications**. It isn't signed with an Apple
developer ID yet, so the first time macOS refuses to open it: click **Done**, open **System Settings →
Privacy & Security**, click **Open Anyway** next to Stream Scheduler and confirm.

**Linux.** Unpack and run `Stream Scheduler/Stream Scheduler`. A keyring (GNOME Keyring or KWallet)
must be running to save sign-ins.

## What it does

- Weekly schedules, series with an end date and one-time streams, created on YouTube a chosen number
  of days before
- Titles and descriptions with `{date}`, `{weekday}`, `{month}`, `{day}`, `{year}`, `{time}`, `{series}`,
  `{number}`, `{nth}`, `{note}`
- Thumbnails, playlists, category, delay and who can watch
- Change, skip or cancel a single stream; check and repair what was scheduled; preview before sending
- Alerts by email, Discord, Slack and Pushover, with the stream's picture when it is scheduled
- Church year pictures: the picture of each stream's season or feast day, `{season}` and `{feast}` in
  titles, and a channel banner that can follow the season
- YouTube, Wix, WordPress and webhooks, each with a step-by-step setup guide
- A persistent YouTube stream key: your encoder keeps the same key every week; starting and ending
  automatically with OBS, per channel or per schedule
- OBS on this or a second computer: opened and checked before each service (open, right stream key),
  with an alert when it is not ready; the app never goes live for you
- On Windows, optionally: automatic sign-in for a streaming account, locked straight away, and waking
  from sleep before streams
- Sign-ins kept in the system keychain
- Tray, start at login, catch-up after the computer was off, backup and restore, a notice of new versions
