# Changes

## 0.1.0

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

## 0.0.11 (alpha)

- **Copy a schedule.** *Copy* on the Schedules page opens a new schedule like the one you copied, for
  example next year's Thanksgiving Eve service on its new date. Nothing is saved until you press Save, and
  the original's changes to single dates are not copied.
- **One-time schedules use their own thumbnail.** A new one-time schedule starts with "Follow the church
  year" off, so a special service (Thanksgiving Eve, an anniversary) shows the picture you chose for it, not
  the season's. A new weekly schedule still starts with it on, and the switch stays as you set it.

## 0.0.10 (alpha)

**Fixed**

- **Adding church year pictures could crash the app.** If the app's once-a-minute check finished while the
  file window was open, the Settings page was redrawn underneath it, and choosing the picture then failed
  or closed the app. Choosing a picture now works whenever the check runs.
- **The Settings page no longer redraws every minute,** which folded the feast-day rows and jumped back to
  the top while you were working in it.

## 0.0.9 (alpha)

**Church year pictures**

- **Choose your church's calendar** in a welcome window on first start, or in Settings → Church year:
  Lutheran (three-year or one-year lectionary), Roman Catholic, Anglican / Episcopal, Methodist,
  Presbyterian / Reformed or Orthodox (new or old calendar).
- **A picture for each season and feast day,** your own, kept in the app's folder and in backups. Each
  stream gets the picture of its service date, falling back from the feast day to its season and then to
  the schedule's own thumbnail. A Saturday service at 4 PM or later counts as Sunday (the
  Easter Vigil as Easter); Christmas Eve has its own.
- **`{season}` and `{feast}`** can be used in titles and descriptions. Upcoming shows the day in the church
  year and which picture a stream will get, and tells you when a picture file is missing.
- **The channel banner can follow the season** (a switch per channel, off by default). Switching it off
  puts the old banner back.
- Schedules and single streams choose whether to follow the church year; existing ones do not change.

**The picture in "Stream scheduled" alerts**

- **Each "Stream scheduled" alert names the stream's picture** and whether YouTube took it ("Picture:
  Advent picture ✓ set on YouTube", or "✗ YouTube refused it" with YouTube's reason).
- **A small copy of the picture** comes with the alert by email, Discord and Pushover. Slack gets the line
  only. If the picture cannot be attached, the alert still goes out without it.
- **The tray's "Stream scheduled" pop-up shows the picture** as its icon, unless YouTube refused it.
- "Stream scheduled" alerts stay off until you switch them on (Alerts).

**Smaller changes**

- After installing, the welcome window waits until the Unattended PC guide is closed, and starting that
  guide again while it is open brings the open one forward.

Church year thumbnails are confirmed on a real channel. The channel banner and the pictures in alerts
passed the automated tests but are **not yet confirmed on a real channel or real alert accounts**. Try them
once before relying on them.

## 0.0.8 (alpha)

**OBS, checked before each service**

- **Connect OBS** (Destinations → Add OBS): OBS Studio 28 or newer, on this computer or another
  computer on the same network, through OBS's built-in remote control. A guide shows what to switch
  on in OBS; on this computer, *Fill in* reads the port and password from OBS's own settings.
- **Choose an OBS in a schedule.** By default 55 and 20 minutes before each stream, the app checks
  that OBS is open, and that its stream key is the one the YouTube stream is bound to. If not, you are
  told on your alert channels, again at the second check if nothing changed, and when it is fixed.
  Keys are named by their YouTube titles and never shown or saved.
- **Open OBS before a service** on the computer where the app runs, by default 60 minutes before,
  with the profile and scene collection you choose, if it is not open already.
- **Check OBS** on a stream, or *Check now*, looks straight away. The Upcoming page shows the result.
- **The app only looks.** It never starts or stops a stream, switches a scene, closes OBS or
  changes a setting in it. Going live stays with the people at the computer.
- OBS's remote control is not encrypted: keep it on your own network and never open port 4455 on
  your router.

**Unattended PC (Windows, optional, off by default)**

- **Automatic sign-in** for a standard account made for streaming, so the app and OBS get ready
  with nobody at the computer. Built in: Sysinternals is not needed.
- **Lock right after it starts**: only the automatic sign-in at start-up is locked, not a person
  signing in later.
- **Wake before streams**: from sleep, a few minutes before a stream is created and before OBS is
  opened or checked.
- **Read the risks first.** The guide (Settings → Unattended PC, or the unticked choice on the
  installer's last page) explains them, and goes on only once you tick "I understand the risks": any
  administrator of the computer can read the stored password, the desktop is unlocked for a few
  seconds after each start, and anyone who can switch the computer on reaches the locked account
  without the password. Administrator accounts are refused. Turning it off deletes the password.

**Also**

- **Start and end automatically, per schedule:** "Start automatically when OBS connects" and "End
  automatically when OBS stops" are now two switches, on the channel's Options and in each schedule;
  a schedule that does not change them follows the channel, as before.
- Starting the app while it runs shows its window instead of a message.

## 0.0.7 (alpha)

- **The look of the website, in the app.** Its gradient of indigo, violet and coral is on a line along
  the top of the window, the main buttons, the switches, the date leaves and the page titles, and the
  headings are in the website's typeface. Where things are and what they do has not changed.
- **A soft glow** under the main buttons and under the next stream on the Upcoming page.
- **Small animations.** A page fades in and a band of light crosses its title; the menu's marker and
  the switches slide; a ring spreads from the green light while auto-scheduling is on; and a light
  runs along the top line while the app is working, so you can see that it is busy.
- **Settings → Animations** switches them off for a still window. Nothing moves while the window is
  closed to the tray.

The new look passed the automated tests but is **not yet seen on a real Windows PC or Mac**. Please
report anything that looks wrong or feels slow.

## 0.0.6 (alpha)

- **A new icon.** The calendar now has two arrows going round its dot, for a stream that comes round
  by itself. It is in the window, the tray, the taskbar and your applications menu, with a simpler
  drawing at the small sizes. Nothing else about the app has changed.
- **Leaven Labs has a home page:** [www.leavenlabs.org](https://www.leavenlabs.org). The About
  window and the README point there now.

## 0.0.5 (alpha)

- **Alerts.** A new page sets up email, Discord, Slack and Pushover, each with a step-by-step guide
  and a test message. You are told when a stream could not be scheduled (or its start came without
  it), when a sign-in stopped working (asked once a day), and, if you like, in a weekly summary and
  for every new stream with its link.
- **Series with a first and a last date,** such as Wednesdays in Lent. `{series}`, `{number}`,
  `{nth}` and `{note}` join the names you can use in titles and descriptions.
- **Thumbnails:** one per schedule, and another for a single stream when you want.
- **More YouTube settings:** playlist, category and delay for a channel; who can watch and the
  playlist for a schedule.
- **Cancel** deletes a scheduled stream from YouTube and skips its date. Deleting a schedule offers
  to delete its coming streams too.
- **Preview what is sent,** in the schedule window: the next streams with every setting, and what
  YouTube would refuse. Nothing is sent.
- **More websites:** a guide for WordPress, and a web address (webhook) for Zapier, Make and others.
- **Reconnect** gives a destination a new sign-in without losing its schedules.
- **Backup and restore** in Settings: everything but the sign-ins, in one file.
- **A notice when a newer version is out.** Once a day the app asks GitHub for this project's
  releases; it can be switched off in Settings.
