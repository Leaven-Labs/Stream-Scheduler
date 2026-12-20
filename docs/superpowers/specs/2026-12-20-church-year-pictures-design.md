# Church year pictures: design

Date: 2026-12-20. Status: draft for approval (reviewer's questions answered by the user).

## Intent

Churches that stream services want the stream's picture to fit the day: a violet picture in Lent, a
candlelit one on Christmas Eve, without changing it by hand each week. The channel banner should follow
the season too. Each church brings its own pictures (logo, colours, tag line): the app ships none of
its own and never draws on them. The app's job is to know the church year of the church's own
tradition, on the date each service takes place, and to send the right picture at the right time.

## Goals

1. **Denomination.** The user chooses their tradition; it decides which seasons and feast days exist,
   their names and their dates. Chosen in a new first-run welcome window, editable in Settings.
2. **Pictures per season and per feast day.** In Settings, every season has a *stream thumbnail* slot
   and a *channel banner* slot; every feast day has a *stream thumbnail* slot. All are optional.
3. **Per schedule:** a "Follow the church year" switch in the schedule window. The existing thumbnail
   button stays.
4. **Per stream:** the same switch in "Edit this stream only", to override the calendar for one date.
   The existing per-stream thumbnail stays.
5. **Channel banner:** the app changes the YouTube channel banner when a season starts. A switch in
   Settings, off by default.
6. **Extras (all chosen by the user):** `{season}` and `{feast}` in titles and descriptions; a season
   tag on each stream in Upcoming; an alert when a coming season or feast has no picture; the actual
   picture of each stream in *Preview what is sent*.

## Non-goals

- Drawing text (time, date) onto pictures, or recolouring them. A later round.
- Pictures for Facebook, Wix, WordPress or webhooks. Only YouTube gets pictures.
- Changing the channel banner on single feast days. The banner follows seasons only.
- Changing how a schedule's own thumbnail is stored (it stays a file path, as now).
- Fetching the calendar from the internet.

## Anti-goals (a failure even if it works)

- An existing user's streams change picture without them turning anything on.
- The channel's description or keywords are lost when the banner changes.
- A wrong date for a season or feast. Dates must be tested per tradition against published calendars.
- A long, cluttered Settings page that makes seventeen empty slots look like work to do.

## Constraints

- Python + PySide6-Essentials only; no new dependency. Image sizes are read with Qt's `QImageReader`
  (works off the window's thread).
- Works offline, for any year.
- The existing YouTube sign-in scope (`auth/youtube`) is enough for banners; no new sign-in.
- Backups stay one file; old backups still restore.
- The app's plain-English voice in every label and message, as in the rest of the app.

## Approaches (chosen by the user)

| Decision | Options considered | Chosen | Why |
|---|---|---|---|
| Church year dates | **A. Calculated in the app** from Easter (computus) and Christmas, per tradition; B. an online calendar service; C. date tables shipped with the app | A | Offline, any year, no updates, no outside dependency. B fails when the site is down; C runs out. |
| Where pictures live | **A. Copied into the app's folder** when chosen; B. left where the user keeps them (as schedule thumbnails are) | A | A moved or renamed file cannot quietly break a stream; one file used in several slots is stored once. |
| Backups | **A. Pictures inside the existing backup file**; B. a zip with a pictures folder; C. leave pictures out | A | Still one file to carry to another PC; old backups restore as before. Grows by the pictures' size. |
| Channel banner timing | Part of the app's existing once-a-minute check, catching up at start | (only sensible way) | Same as how streams are scheduled; no new timer. |

## The design

### 1. Traditions (denominations)

Choices, as shown to the user:

| Choice | Calendar rules |
|---|---|
| Lutheran, three-year lectionary (LSB / ELW) | Revised Common Lectionary family |
| Lutheran, one-year lectionary | Historic; adds the pre-Lent Sundays (Septuagesima, Sexagesima, Quinquagesima) |
| Roman Catholic | Roman calendar (Christmas season to the Baptism of the Lord; Ordinary Time) |
| Anglican / Episcopal | RCL family |
| Methodist | RCL family |
| Presbyterian / Reformed | RCL family |
| Orthodox | Julian-computed Pascha; sub-choice *New calendar* (fixed feasts on Gregorian dates, e.g. Nativity Dec 25) or *Old calendar* (fixed feasts 13 days later, e.g. Nativity Jan 7) |
| No church calendar | Only Christmas and Easter (below) |

Not set = the feature is off: no slots, no tags, `{season}`/`{feast}` stay as typed.

**Seasons and feast days (Lutheran three-year as the reference):**

- Advent (4th Sunday before Dec 25 to Dec 24). Feasts: none.
- Christmas (Dec 25 to Jan 5). Feasts: Christmas Eve, Christmas Day. Christmas Eve **belongs to
  Christmas**: with its own slot empty it uses the Christmas picture, and its `{season}` and Upcoming
  tag say Christmas. The same holds for any feast a tradition lists under a season its date is not in
  (each feast has a parent season for pictures and names, which may differ from the season of its
  date). *(User's decision.)*
- Epiphany (Jan 6 to the day before Ash Wednesday). Feasts: Epiphany, Baptism of Our Lord,
  Transfiguration (last Sunday before Ash Wednesday).
- Lent (Ash Wednesday to the Saturday before Palm Sunday). Feasts: Ash Wednesday.
- Holy Week (Palm Sunday to Holy Saturday). Feasts: Palm Sunday, Maundy Thursday, Good Friday.
- Easter (Easter Day / Vigil to the day before Pentecost). Feasts: Easter, Ascension (Easter + 39).
- Pentecost / Time after Pentecost (Pentecost to the Saturday before Advent). Feasts: Pentecost,
  Holy Trinity, Reformation, All Saints, Christ the King (last Sunday before Advent).

Other traditions vary names, boundaries and the feast list (Catholic: Christmas runs to the Baptism of
the Lord, Ordinary Time in two parts, no Reformation, Transfiguration Aug 6; one-year Lutheran: a
pre-Lent season; Orthodox: Nativity Fast, Nativity, Theophany, Great Lent from Clean Monday, Holy
Week, Pascha, Pentecost, after Pentecost). The exact table per tradition is the builder's to define,
**each tested against a published calendar for at least three years** (2026, 2027, 2028), including a
late Easter and an early Easter.

**No church calendar:** seasons Christmas (Dec 1 to Jan 6) and Easter (Palm Sunday to the Sunday after
Easter); feasts Christmas Eve, Christmas Day, Good Friday, Easter. Outside them, the schedule's own
thumbnail. *(My call; the user can correct.)*

**Observed-on-Sunday feasts.** Reformation and All Saints: a service on a **Sunday** uses the Sunday
they are kept on (last Sunday of October; first Sunday of November); a service on a **weekday** uses
the real date (Oct 31; Nov 1). Same rule wherever a tradition keeps a feast on a nearby Sunday.
Epiphany (Jan 6) is the real date, except in Roman Catholic, where the builder follows the US rule
(the Sunday from Jan 2 to 8), noted as a limitation.

**The day that counts** is the service's own date and time as the stream will happen (after any
per-stream time change), never the day the stream is created. **An evening service counts as the next
day** when that day is a Sunday and the service's own day is not a feast day: a service starting at **4 PM or later** gets the next
day's season, feast, picture and names. So a Saturday-evening service before Advent 1 is the First
Sunday in Advent, and the Easter Vigil is Easter. Christmas Eve is the exception that stays put: a
service on Dec 24 from 4 PM is always Christmas Eve, and before 4 PM it is Dec 24's own day (Advent,
or the Fourth Sunday in Advent when Dec 24 is a Sunday, as in 2028). *(User's decision; 4 PM is my
call.)* The calendar's functions therefore take a date **and time**.

### 2. First-run welcome

A new window, shown once:

- to a new install (no destinations and no schedules), on first opening;
- to an existing user once after updating (setting `welcomed` is missing).

Pages: (1) Welcome: one paragraph on what the app does. (2) "Your church's calendar": the
denomination list (plus the Orthodox sub-choice), with a line saying it can be changed in Settings and
"Skip" is fine. (3) Next steps: a button "Connect a YouTube channel" opening the existing YouTube
guide (shown only when no YouTube channel is connected), and a line pointing to Settings → Church year
for pictures. Closing it at any point sets `welcomed`. *(Page content is my call.)*

### 3. Settings → Church year

A new section on the Settings page:

```
Church year
  Denomination   [ Lutheran, three-year (LSB / ELW) ▾ ]
  Change the channel banner when the season changes   [ off ]
     (with more than one YouTube channel: a tick box per channel)

  Season / day            Stream thumbnail              Channel banner
  Everyday                —                             [everyday-wide.png] ✕
▸ Advent                  [advent.png]  ✕               [advent-wide.png] ✕
▾ Christmas               [xmas.png]    ✕               [xmas-wide.png]   ✕
    Christmas Eve         [candlelight.png] ✕
    Christmas Day         Uses Christmas's picture [Choose…]
▸ Epiphany                Choose…                       Choose…
  …
  This year: Advent Nov 29 – Dec 24 · Christmas Dec 25 – Jan 5 · …
```

- Seasons are rows; their feast days fold under them, closed by default.
- An empty feast slot reads "Uses <season>'s picture"; an empty season slot reads "Uses each
  schedule's own thumbnail" (thumbnail) or "Uses the everyday banner" (banner; "Banner stays as it
  is" when the everyday slot is empty too).
- Each slot: a small preview, Choose…, and ✕ to clear.
- "This year" lists the coming twelve months of season dates for the chosen tradition, so the user can
  check them against their own calendar.
- Changing the denomination keeps pictures for seasons/feasts that exist in both traditions (matched by
  a stable id such as `advent`, `good_friday`) and drops the rest after a confirmation that names them.

**Picture rules, checked when chosen (the message says what is wrong, in plain words):**

- Stream thumbnail: JPG or PNG, at most 2 MB (as today). Recommended 1280×720, said in the hint.
- Channel banner: JPG or PNG, at most 6 MB, at least 2048×1152, 16:9. The hint says YouTube shows only
  the middle strip (about 1235×338) on every screen, so text and logos belong there.

### 4. Storage

- Pictures are copied to `<data dir>/pictures/<sha256>.<ext>` when chosen; slots refer to them by that
  name, so one file in several slots is stored once. A picture no slot uses any more is deleted when
  settings are saved.
- `settings.church_year = {"tradition": "...", "orthodox_calendar": "new"|"old",
  "thumbnails": {slot_id: file}, "banners": {season_id: file}, "banner_everyday": file, "banner_channels": [destination ids]}`.
- On a YouTube destination: `banner_original` (the channel's `bannerExternalUrl` before the app first
  changed it) and `banner_last` (what the app last set: season id + year + picture).
- Schedule: `follow_church_year: bool`. Missing = off, so **existing schedules do not change**. New
  schedules: on when a tradition is set. *(My call.)*
- Per-stream override: `overrides[date]["church_year"]: true|false`, missing = as the schedule.
- **Backup** gains `"pictures": {file: base64}` beside `"data"`. Restore writes them back to the
  pictures folder. A backup without it restores as now. A backup naming a picture it does not hold
  restores with that slot empty and says so.

### 5. Which picture a stream gets

First match wins:

1. The stream's own thumbnail (Edit this stream only), as today.
2. If the stream follows the church year (per-stream switch, else the schedule's): the feast day's
   picture, then the season's picture.
3. The schedule's own thumbnail, as today.
4. None: YouTube's own picture.

One function decides this (`engine` today puts the thumbnail on each upcoming item; it moves there)
and returns the picture and why ("Good Friday picture", "Lent picture", "schedule's own"), used by
Upcoming, Preview and the stream itself.

**Already-created streams.** The created entry remembers the picture it was sent with. When the
picture a stream should have changes (a slot filled or changed, a switch flipped, a tradition
changed), the next check sends only the thumbnail again (`youtube.dress`), not the whole stream.
Streams created before this feature, with no remembered picture, count as already right: nothing is
sent again on upgrade.

### 6. Schedule and stream windows

- **Schedule window:** a "Follow the church year" switch next to the Thumbnail row, with a line under
  it: "Uses the picture of the season or feast day of each service, from Settings → Church year. This
  schedule's thumbnail is used when there is none." Disabled, with a link to Settings, when no
  tradition is set.
- **Edit this stream only:** a switch "Follow the church year for this stream", starting at the
  schedule's value, with a line naming what it gives: "Third Sunday in Advent · uses the Advent
  picture". "Use the schedule's own again" clears it too.

### 7. Channel banner

- `youtube.set_banner(token, path)`: upload with `channelBanners.insert` (upload endpoint), then read
  the channel with `channels.list part=brandingSettings mine=true`, set
  `brandingSettings.image.bannerExternalUrl` to the returned URL, and send **the whole
  `brandingSettings` back** with `channels.update part=brandingSettings`, so the description and
  keywords are kept.
- Checked in the once-a-minute round and at start: for each channel in `banner_channels`, the season
  of today (local date). If that season has a banner picture and the channel's last banner (remembered
  on the destination: season id + year + picture) differs, set it. A season without a banner picture
  leaves the banner as it is.
- A season without a banner picture uses the **everyday banner**; if that is empty too, the banner is
  left as it is.
- **Turning it off puts the original back.** The first time the app changes a channel's banner, it
  saves the channel's current banner URL (`banner_original`). When the switch is turned off, the
  channel is unticked, or the denomination is set to none, the next check sets that URL back (no
  upload: `channels.update` with the saved URL) and clears `banner_last`. If the channel had no banner
  before, the app says in History that it cannot remove a banner and leaves the last one. *(User's
  decision.)*
- Changing the current season's banner picture in Settings sets it at the next check.
- Success and failure go to History like a stream. Failure: retried after the usual retry delay;
  alerted once through the existing alerts, with YouTube's reason.

### 8. `{season}` and `{feast}`

- `{season}`: the season's name in the tradition's own words ("Advent", "Ordinary Time").
- `{feast}`: the day's name in the church year: the feast day ("Good Friday"), else on a Sunday the
  Sunday's name ("Third Sunday in Advent", "Twenty-First Sunday after Pentecost"), else empty. An
  empty value leaves no double spaces in the title (titles already collapse spaces).
- Added to the variable buttons under Title and Description, only when a tradition is set; without
  one they stay as typed, as unknown variables do now.
- Sunday names follow each tradition's own wording and numbering; the builder tests them.

### 9. Upcoming tag

Each stream on the Upcoming page shows a small tag: the `{feast}` or season name, and, if it follows
the church year, which picture it gets ("Advent picture", "No Advent picture: schedule's own").

### 10. Missing-picture alert

Through the existing alerts, once per occasion: 14 days before a season or feast day on which a
stream of a schedule that follows the church year will take place, when that occasion would fall back
to its season's or the schedule's own picture because its own slot is empty. Only for **seasons**, and
for feast days that have a stream on them; a feast falling back to a season picture that exists is not
alerted. Banner: 14 days before a season starts when the banner switch is on and neither that season nor the
everyday slot has a banner picture. *(Thresholds are my call.)*

### 11. Preview what is sent

The Thumbnail row shows the picture itself (small) and why it was chosen, for each of the next streams,
including across a season change.

## Left to the builder

- The per-tradition season and feast tables and Sunday-naming rules, with tests against published
  calendars.
- Exact placement and styling within the existing look (ui.py), wording within the app's voice.
- Module layout (a new `churchyear.py` for the calendar is expected).
- README, release notes and website updates describing the feature.
- Screenshots tool (`tools/screenshots.py`) and the demo data (`demo.py`) gaining the new window and
  section.
