<p align="center">
  <img src="web/img/lenta-logo.png" alt="LENTA" width="320">
</p>

<p align="center">
  <b>Your own streaming service at home.</b><br>
  A free, self-hosted media server for your movies, TV shows, live TV, music, audiobooks and photos,<br>
  with a web player and apps for Android TVs, phones and tablets.<br>
  Created with the idea to give us more power, flexibility and privacy than Plex and Jellyfin.
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-1.41.3-8a5cf6">
  <a href="docs/DOCKER.md"><img alt="Docker image" src="https://img.shields.io/badge/Docker-ghcr.io%2Fvladsavekovv%2Flenta-2496ED?logo=docker&logoColor=white"></a>
  <img alt="Ubuntu" src="https://img.shields.io/badge/Ubuntu-24.04%20%7C%2026.04-E95420?logo=ubuntu&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white">
  <a href="#-the-android-apps"><img alt="Android TV" src="https://img.shields.io/badge/Android%20TV-7%2B%20%C2%B7%20in%20testing-3DDC84?logo=android&logoColor=white"></a>
  <a href="#-the-android-apps"><img alt="Android phones and tablets" src="https://img.shields.io/badge/Android%20phone%20%26%20tablet-8%2B-3DDC84?logo=android&logoColor=white"></a>
  <img alt="License: Unlicense (public domain)" src="https://img.shields.io/badge/license-Unlicense%20%C2%B7%20public%20domain-2ea44f">
</p>

<p align="center">
  <a href="#-quick-start"><b>Quick start</b></a> ·
  <a href="#-the-android-apps"><b>Android TV, phone and tablet</b></a> ·
  <a href="docs/DOCKER.md"><b>Docker</b></a> ·
  <a href="docs/INSTALL.md"><b>Install guide</b></a> ·
  <a href="docs/USER-GUIDE.md"><b>User guide</b></a> ·
  <a href="docs/INSTALL.md#troubleshooting"><b>Troubleshooting</b></a> ·
  <a href="docs/INSTALL.md#faq"><b>FAQ</b></a>
</p>

<p align="center"><img src="docs/images/every-screen.jpg" alt="LENTA on an Android television and two phones" width="100%"></p>

<p align="center"><sub>One server in your home. The same library on the television, the phone, the tablet and the computer.<br>Real screenshots, from a living-room television and a phone in everyday use.</sub></p>

---
I wanted a media organizer which gives me more than what Plex and Jellyfin do. This project is and probably is going to be forever work-in-progress.

The Android app is stable now and good to use day to day. Support for Samsung TVs from 2017 onwards is still work in progress - you will see it in the source and you are very welcome to try it, just do not expect it to be smooth yet.

I am doing this just for the fun of it - I am in no way a professional. This project is completely FREE to everyone. Do whatever you like with it. Contributions and ideas are highly appreciated!

LENTA runs on one Linux machine in your home, reads your media folders, finds posters, descriptions,
cast and trailers, and streams everything to any browser, phone or tablet on your network. When a device
can't play a file as it is, LENTA converts it on the fly, on your graphics card if you have one.

No accounts, no subscriptions, no cloud, no tracking. Your media stays on your disks.

HTTP and HTTPS run side by side out of the box, with LENTA's own certificate or yours ([HTTPS guide](docs/INSTALL.md#https)).

https://github.com/user-attachments/assets/ecd20a9b-4fea-4781-9b54-c5688e15229c

## 📺 The Android apps

<p align="center"><img src="docs/images/android-tv.jpg" alt="A film's page in the LENTA app on an Android television" width="100%"></p>

**A new, fully native LENTA app, made for the television first.** One app for **Android TVs, phones and tablets**: written in Kotlin
with Jetpack Compose and the Media3 player. Nothing in it is a web page. It opens in about a second, moves with the remote without a
jerk, and plays films and channels with the television's own decoder.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/android-tv-library.jpg" alt="A library on an Android television"><br><b>Your library, wide.</b> Artwork made for a big screen, sorting and filters, and Back always returns to the film you came from.</td>
    <td width="50%" valign="top"><img src="docs/images/android-tv-channel.jpg" alt="A live channel playing on an Android television"><br><b>Live TV with the remote.</b> ▲ ▼ change the channel, ◀ ▶ go back and forward, OK pauses. On channels that keep their past, start the programme again.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/android-tv-themed.jpg" alt="A themed section on an Android television"><br><b>Home with a theme.</b> The same banner, rows and themed sections you arranged in the browser.</td>
    <td width="50%" valign="top"><img src="docs/images/android-tv-outnow.jpg" alt="Out Now on an Android television"><br><b>Out Now and Coming soon.</b> What has just come out that you do not have. Put it on My list from the sofa.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/android-tv-home.jpg" alt="Home on an Android television"><br><b>Go on where you stopped.</b> Continue watching, My list and your channels, in step with every other screen.</td>
    <td width="50%" valign="top"><img src="docs/images/android-tv-live.jpg" alt="The channels on an Android television"><br><b>All your channels.</b> With logos, what is on now, and a guide.</td>
  </tr>
</table>

<p align="center"><img src="docs/images/phones.jpg" alt="Four screens of LENTA on an Android phone" width="100%"></p>
<p align="center"><sub>LENTA on an Android phone.</sub></p>

| | **LENTA for Android** | **The new native app** |
|---|---|---|
| **For** | Phones and tablets | Android TVs, phones and tablets |
| **State** | ✅ Stable, for every day | 🧪 In testing. Not in the downloads yet |
| **Android** | 8 or newer | 7 or newer |
| **Movies, TV shows, Live TV, guide** | ✅ | ✅ |
| **Search, My list, themed Home, Out Now** | ✅ | ✅ |
| **Quality, soundtrack, subtitles, speed, Skip intro** | ✅ | ✅ |
| **Music, audiobooks, photos, Activity** | ✅ | ✅ |
| **Get it** | In LENTA: *Settings › LENTA app › Download the Android app (APK)* ([how](docs/USER-GUIDE.md#android-app-apk)) | Follow this page |

On a **Samsung TV** there is a [separate app](docs/SAMSUNG-TV.md), still work in progress. On everything else, open LENTA in the browser.

## 🚀 Quick start

### 🐳 With Docker

On anything with a 64-bit Intel or AMD processor that runs Docker: a NAS, a mini PC, a server, an old laptop.

```bash
mkdir lenta && cd lenta
curl -fsSLO https://raw.githubusercontent.com/vladsavekovv/lenta/main/compose.yaml
# point the two media lines in compose.yaml at your own folders, then:
docker compose up -d
```

To update later: `docker compose pull && docker compose up -d`. Graphics card and TV tuner work in the container too:
[**the container guide**](docs/DOCKER.md) says which lines to uncomment.

### 🐧 Or straight onto Ubuntu

24.04 / 26.04, 64-bit x86, with no container in the way:

```bash
git clone https://github.com/vladsavekovv/lenta.git
cd lenta
sudo ./deploy/install.sh
```

Same server either way, same FFmpeg, same data folder you can move later.

### Then

1. Let LENTA read your media (Ubuntu install only): `sudo setfacl -R -m u:lenta:rX -m d:u:lenta:rX /path/to/media`
2. Open `http://<server-address>:8484` and create the administrator account.
3. Paste a free [TMDB API key](https://www.themoviedb.org/settings/api) in **Settings › Metadata › TMDB and language**.
4. Add your libraries in **Settings › Libraries › Manage libraries**.

**👉 New to this? Follow the [step-by-step install guide](docs/INSTALL.md).** It covers requirements,
permissions, NAS shares, graphics cards, phones, remote access, updates, backups and troubleshooting.

## 🆕 What's new

The big things since 1.9, up to **1.41**. Every version is in the [changelog](CHANGELOG.md).

### 📺 Live TV you can go back in

<p align="center"><img src="docs/images/livetv-back.jpg" alt="A channel watched from the beginning of the programme" width="100%"></p>

**Missed the beginning? Start the programme again.** A channel from an internet provider that keeps its past can be watched from
any moment of the last 24 hours. Press *From the beginning*, jump back ten seconds, pause for as long as you like, and *Back to
live* when you want to. The guide goes back too: press something that was on this morning, and it plays.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/livetv-page.jpg" alt="The Live TV page"><br><b>A channel list from your internet provider.</b> Paste the M3U address and the channels are there, with logos, guide and categories, each once and in its best quality. The small clock marks the ones you can go back in.</td>
    <td width="50%" valign="top"><img src="docs/images/livetv-guide-now.jpg" alt="The guide"><br><b>A guide for everything.</b> From the provider, or read from the broadcast when you use a USB tuner. A size for the sofa, and one for the desk.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/livetv-past.jpg" alt="A past programme in the guide"><br><b>Yesterday evening is still there.</b> Go <i>Earlier</i>, press a programme and choose <i>From the beginning</i>.</td>
    <td width="50%" valign="top"><img src="docs/images/tv-back.jpg" alt="The same on a television"><br><b>With the remote as well.</b> ◀ and ▶ go back and forward, ▼ goes to the buttons.</td>
  </tr>
</table>

**Only your server speaks to the provider.** Your televisions, phones and computers get everything from LENTA: the channels, the logos
and the guide. The provider sees one player, however many are watching. ([How it works](docs/USER-GUIDE.md#live-tv-from-the-internet))

### 🎄 Home with a theme

<p align="center"><img src="docs/images/themed-holiday.jpg" alt="The Holiday Wonderland section on Home" width="100%"></p>

**Wide sections with a background of their own.** Christmas, Halloween, Easter, Valentine's Day and New Year are ready, and come and go
by themselves. Or make your own from plain words ("80s action", "boxing"), your own titles, your own order and your own picture.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/themed-own.jpg" alt="A section made by hand"><br><b>Your own journey.</b> Any picture, any words, any titles. LENTA fits the picture to every screen.</td>
    <td width="50%" valign="top"><img src="docs/images/themed-editor.jpg" alt="The editor"><br><b>You see it as you make it.</b> LENTA finds what fits; you take out, add and drag into order.</td>
  </tr>
</table>

### 🔎 A search that understands you

<p align="center"><img src="docs/images/search.jpg" alt="Searching for 80s horror" width="100%"></p>

"80s horror", "nolan space", "hanks war": words in any order, matched with titles, people, genres, years, topics and
descriptions. A misspelled word is put right. The search runs on your server and asks nobody.

### 🍿 Out Now and Coming soon

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/out-now.jpg" alt="Out Now"><br><b>What has just come out that you do not have.</b> The films and series of the last month, without the ones on your server.</td>
    <td width="50%" valign="top"><img src="docs/images/coming-soon.jpg" alt="Coming soon"><br><b>What people are waiting for.</b> The coming year, most anticipated first. Put a title on My list and its date stays current.</td>
  </tr>
</table>

### 📊 Activity

<p align="center"><img src="docs/images/activity.jpg" alt="The Activity page" width="100%"></p>

**Who is watching now, what was watched most, on which screen, and how well it played.** Hours by day and by time of the week, a page
for every user, and what the server had to convert and why. Everybody sees their own; only the administrator sees all. It stays in
your database and goes nowhere.

### 📱 On the phone

**Edge to edge.** In the Android app the picture on Home now runs up behind the clock, and the menu floats over the page. Turn the phone
and the film fills the screen; press Home and it goes on in a small window. ([All about the apps](#-the-android-apps))

### 🖥️ On the television

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/tv-library.jpg" alt="A library on a television"><br><b>You are never lost.</b> Back returns to the very film you came from, however far you had walked, and a library is as quick at its end as at its start.</td>
    <td width="50%" valign="top"><img src="docs/images/audio-choice.jpg" alt="Choosing the soundtrack"><br><b>Choose the soundtrack before you press Play.</b> Video and Audio say what a film is made of, and LENTA remembers your choice for that film or series.</td>
  </tr>
</table>

### And also

| | |
|---|---|
| 💬 **Subtitles from a file** | Send a .srt, or the .zip, .rar or .7z you downloaded. The language is read from the name, and old Cyrillic encodings arrive readable. |
| 🤖 **Voice assistants and automations** | A key for each program, with only the rights you tick. Find, play, pause and move a film between screens, with a live event stream and a [machine-readable contract](server/lenta/contract/assistant.json). |
| 🎭 **Genre tiles** | A row of genres on top of a library, wearing the artwork of its best film. |
| 🎬 **Films that go on where you left them** | Whatever the file is like: a soundtrack added later, one that ends early, or a stream no browser can begin in the middle of. |
| 🔁 **Survives a restart of the NAS** | LENTA says that the storage is away, and goes on by itself when it is back. |
| 📦 **Your Plex history** | An importer, run from the command line, for what you have watched and where you stopped ([changelog](CHANGELOG.md), 1.22.0). |
| 🔐 **A security review** | Sessions that end when you sign out, limits on wrong passwords, and a guard on everything the server fetches. |

<details>
<summary><b>Older news: 1.8 and 1.9</b></summary>

### What was new in 1.9

- 🍿 **What the streaming services you pay for are showing**, as a row on Home for each one — in your
  country, not globally. A title opens the service in a new tab; nothing plays in LENTA and nothing is
  downloaded. Anything already on your server is left out, so you are never sent out for a film you own.
  It needs no new key: it works through the TMDB key you already have.
  (*Settings › Streaming services*. Availability data from JustWatch.)

### What was new in 1.8

Everything since 1.2 has gone into two things: **live television**, and **watching on a TV**.

**Live TV — it plays now.** 1.4 could find a USB tuner and scan it; since 1.6 you can watch what it finds.
- 📺 **Channels play.** LENTA tunes a free input, picks that one programme off the multiplex and sends it
  to the same player everything else uses. A channel already in H.264 and AAC is passed through untouched;
  only the ones that need it are converted, on the graphics card when there is one.
- 📅 **A programme guide**, read from the broadcast itself — no internet service and no subscription. What
  is on now and next appears under every channel, and the **Guide** page shows the grid. The multiplexes
  nobody is watching fill themselves in between viewings, and a viewer always outranks that sweep.
- ⚡ **Channels stay ready.** Going back to a channel you were just watching is instant: up to five are kept
  warm for half an hour each, and starting a new one never disturbs the one already playing. Channel ▲ and
  ▼ on a TV remote change channel.
- 🖼️ **Every channel has artwork**, matched by name against the station's own logo, with a monogram for
  whatever is left over — and your country decides which version of a channel you get.
- 🔢 Channel numbers are the ones the network asks for, a channel carried on two frequencies is listed
  once, and scrambled channels arrive hidden.
- 🏠 **Put your own channels on Home**, as a row of their own alongside your films.

**Watching on a television.**
- 📱 A **Samsung TV app**, installed from your own server, for every Samsung set from **2017 onwards** —
  sets before 2023 get the whole client rewritten for their older engine. See the
  [Samsung TV guide](docs/SAMSUNG-TV.md).
- 🎛️ Remote-control navigation throughout: arrows, OK, Back, the play keys and the channel keys.
- 🖥️ A client built for what a television can actually paint, so the picture gets the machine rather than
  the decoration.

**Also since 1.2**
- 🎨 An **HBO Max** theme, and *Redline* renamed to **Netflix**.
- 🎧 An **Audiobooks** library type, with chapters, series, narrators and covers.
- 🖥️ **One Plex-style player bar** for films, episodes, music and audiobooks, with *Playback settings*.
- 🔐 **HTTPS** next to HTTP, set up entirely from *Settings › Network* (screenshot above).
- ⚙️ **One Settings page** with a sidebar, every page rearrangeable.
- Plus a great many smaller fixes; see the [changelog](CHANGELOG.md).

</details>

## ✨ Features

**Watching**
- 🎬 Netflix-style home with a featured banner and rows: *Continue watching*, *Next up*, *Recently added*, *My list*
- 🎞️ Banner trailers for the titles **you** pick: tick *Show the trailer in the Home banner* in a title's Edit dialog
  ([how](docs/USER-GUIDE.md#trailers-in-the-home-banner-tick-them-per-title); none are ticked at first)
- ▶️ Hover previews that play the trailer and carry on to the exact frame on the title page
- 🖥️ A Plex-style player: one player bar for films, episodes, music and audiobooks, with a preview picture on the time bar,
  *Playback settings* (quality, speed, audio, subtitles and their colour, size, position and timing, auto play) and a *Play queue*
- 🔽 Minimise any video into the player bar and keep browsing; the page's trailers play muted meanwhile
- 🎵 Music with repeat, shuffle and a play queue; photo albums with a swipeable viewer
- 🌐 **Live TV from an internet provider**: an M3U or Xtream list in the same channel list, each channel once and in its best
  quality, **going back up to 24 hours** where the provider keeps it, and only the server known to the provider
- 🎄 **Themed sections** on Home, a **search** that takes plain words, **Out Now** and **Coming soon**, and genre tiles
- 📡 **Live TV**: USB tuners found and scanned by themselves (DVB-T/T2 and DVB-C, with the provider and
  its channel numbers read from the broadcast), channels that play in the same player as everything else,
  a **programme guide read from the broadcast**, station logos, channels kept warm so going back to one is
  instant, and m3u and Xtream playlists in the same channel list
- 🎧 Audiobooks: books found in any folder layout, chapters, speed, ±15/30 s, your place kept across devices,
  covers and descriptions from Google Books and Open Library (no key needed)
- 🎨 Seven dark themes, two of them modelled on services you know — a **Netflix** one and an **HBO Max** one,
  both with the menu as a bar along the top — plus poster or landscape artwork, grid, detail and table views
- 🍿 **Streaming services**: a Home row of what Netflix, Max, Disney+ and the rest are showing where you
  live, with anything you already own left out; a title opens that service in a new tab
- ⚙️ One Settings page with a sidebar (yours and the server's), every page rearrangeable

**Your library, done for you**
- 🔍 Understands real-world file names, release names, collection folders and the Plex/Jellyfin layout
- 🖼️ Artwork from your own files, embedded covers, TMDB, Fanart.tv, OMDb and AniList, in the order you choose
- ⭐ TMDB and IMDb ratings, plus Rotten Tomatoes and Metacritic with an OMDb key
- 📖 About panel: director, writers, music, budget, box office, Wikipedia summary, other films in the collection
- 🎞️ Trailers from your own files, Apple TV, KinoCheck's official picks or YouTube, and theme music
- 💬 Subtitles: embedded, next to the file, from a file or archive you send, or downloaded from OpenSubtitles automatically
- ✏️ Edit any title by hand; locked fields survive every refresh

**Streaming that just works**
- ⚡ Direct play when the device can, light repackaging when it nearly can, full conversion when it must
- 🚀 Hardware conversion on NVIDIA (NVENC), Intel Quick Sync and AMD/Intel VA-API, with HDR tone mapping
- 📱 An **Android app for phones and tablets** (APK): full-screen video sideways, a small window when you press Home that
  makes way for another app's sound and then goes on by itself, music and audiobooks with the screen off
- 📺 A **new native app for Android TVs, phones and tablets**, [in testing](#-the-android-apps), and a **Samsung TV app**
  with remote-control navigation
- 🌐 Phone and tablet layouts in the browser, and an installable web app
- 🔐 HTTP and HTTPS side by side, switched and set up from the web page: LENTA's own certificate (renewed by itself)
  or yours (upload PEM/PFX, or point at Let's Encrypt files on the server)
- 👨‍👩‍👧 Several users, each with their own watch history, *My list* and library access, and **Activity**: what was watched, where and how well
- 🤖 Keys for voice assistants and automations, each with only the rights you give it

**Easy to run**
- 🐳 A ready Docker image, or one command to install on Ubuntu and one to update
- 🔒 Runs as its own unprivileged account; your media is only ever read
- 🧰 **Never installs or touches graphics drivers**: it uses the ones you have
- 📂 You choose where its data lives, and can move it later with one command

## 📸 More pictures

<p align="center"><img src="docs/images/home-2026.jpg" alt="The Home screen" width="100%"></p>

<p align="center"><img src="docs/images/home-banner.jpg" alt="LENTA home screen with the featured trailer banner" width="100%"></p>

<details>
<summary><b>Live TV, the player, Settings and the rest</b></summary>

### Live TV

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/livetv-channels.jpg" alt="The Live TV library"><br><b>Your channels, with their logos.</b> Everything the tuner found, in the order the network numbers them, with what is on now under each one. The row of names across the top filters by who provides the channel.</td>
    <td width="50%" valign="top"><img src="docs/images/livetv-guide.jpg" alt="The programme guide"><br><b>The guide.</b> Read from the broadcast itself — no internet service, no subscription, no account. <i>Earlier</i>, <i>Now</i> and <i>Later</i> move through it, and the line marks the present.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/livetv-playing.jpg" alt="A channel playing"><br><b>A channel plays in the same player as everything else</b> — with the things a broadcast has no use for taken away, and a <b>LIVE</b> mark where the clock would be.</td>
    <td width="50%" valign="top"><img src="docs/images/home-channels.jpg" alt="A Live TV row on Home"><br><b>Your own channels on Home.</b> Pick the ones you actually watch and they sit as a row among your films, each showing what is on.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/settings-livetv.jpg" alt="Settings › Live TV"><br><b>Nothing to set up.</b> LENTA finds a USB tuner by itself and scans it once in the background. <i>Settings › Live TV</i> is where you see what it found, how much guide it has collected, and which channels are shown.</td>
    <td width="50%" valign="top"><p align="center"><img src="docs/images/android-app.jpg" alt="The Android app" width="54%"></p><b>The Android app.</b> The same library on a phone, Live TV included: full-screen video sideways, picture-in-picture when you press Home, and music and audiobooks with the screen off.</td>
  </tr>
</table>

### The rest

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/home-banner-2.jpg" alt="Featured banner"><br><b>Featured banner.</b> A title from your libraries plays its trailer in the background, with sound that fades in and out.</td>
    <td width="50%" valign="top"><img src="docs/images/edit-banner-trailer.jpg" alt="Show the trailer in the Home banner"><br><b>You pick the banner trailers.</b> Tick <i>Show the trailer in the Home banner</i> in a title's Edit dialog; until you do, the banner shows pictures only.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/home-rows.jpg" alt="Home rows"><br><b>Home rows.</b> Continue watching with progress bars, new movies, recently added, and rows you make yourself.</td>
    <td width="50%" valign="top"><img src="docs/images/home-top10.jpg" alt="Top 10 row"><br><b>Top 10.</b> The highest-rated titles on your server, with big ranking numbers.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/hover-preview.jpg" alt="Hover preview with trailer"><br><b>Hover previews.</b> Rest the pointer on a title: a larger card plays its trailer, with Play, My list, Watched and the details.</td>
    <td width="50%" valign="top"><img src="docs/images/my-list.jpg" alt="My list"><br><b>My list.</b> Pick one or many titles and remove them in one go.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/player-settings.jpg" alt="Player with playback settings"><br><b>Plex-style player.</b> One player bar for films, episodes, music and audiobooks, with <i>Playback settings</i> for quality, speed, audio, subtitles and auto play.</td>
    <td width="50%" valign="top"><img src="docs/images/settings-menu.jpg" alt="Settings with a sidebar"><br><b>One Settings page.</b> A sidebar with your own settings and the server's; one Save, with Discard, for each page.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/settings-reorder.jpg" alt="Reorder mode"><br><b>Arrange it your way.</b> Reorder mode lets you drag, resize and place the blocks of any Settings page wherever they fit you best.</td>
    <td width="50%" valign="top"><img src="docs/images/settings-https.jpg" alt="HTTP and HTTPS settings"><br><b>HTTP and HTTPS.</b> Both run side by side on ports you choose. Use LENTA's own certificate, upload yours (PEM or PFX), or point at Let's Encrypt files. All from <i>Settings › Network</i>.</td>
  </tr>
</table>

<p align="center">
<img width="1913" height="986" alt="lenta_https" src="https://github.com/user-attachments/assets/66f32757-1aa3-4a61-b9fc-f378b2a9aad2" />
</p>

</details>

<sub>Film posters, artwork, portraits, channel logos and stills in these screenshots belong to their respective owners and are shown only
to illustrate how LENTA displays your own library. They are not part of LENTA and not covered by its license. Many of the pictures
show a library invented for them, with films that do not exist.</sub>

## 📚 Documentation

| Guide | What's in it |
|---|---|
| [**Install guide**](docs/INSTALL.md) | Requirements, installation, first setup, GPU, NAS, remote access, updating, backups, uninstalling, troubleshooting, FAQ |
| [**Docker**](docs/DOCKER.md) | Running it in a container: compose file, user ids, passing in a graphics card or a DVB tuner, updating, building it yourself |
| [**User guide**](docs/USER-GUIDE.md) | Naming your files, libraries, the apps, themes, subtitles, trailers, metadata and artwork, users, shortcuts, API |
| [**Samsung TV**](docs/SAMSUNG-TV.md) | !! WORK IN PROGRESS !! Watching on a Samsung TV: the TV's browser, or the LENTA TV app installed from your server |
| [**Contributing**](CONTRIBUTING.md) | Running from source, project layout, rebuilding the Android app, sending changes |
| [**Third-party notices**](THIRD-PARTY-NOTICES.md) | The open-source pieces and data services LENTA uses |

## 🧩 How it fits together

```mermaid
flowchart LR
    F["📂 Your files<br>local disks · NAS"] --> S
    C["📡 Your channels<br>USB tuner · internet provider"] --> S
    S(["<b>LENTA server</b><br>Python · SQLite · FFmpeg<br>port 8484"])
    S -->|home network or VPN| T["📺 Android TV"]
    S --> P["📱 Phone and tablet"]
    S --> W["💻 Any browser"]
    S --> G["📺 Samsung TV"]
```

- **Server** (`server/`): Python (FastAPI) with an SQLite database. Scans folders, fetches metadata,
  decides how each file is played and runs FFmpeg when it has to convert.
- **Web client** (`web/`): plain HTML, CSS and JavaScript, nothing to build. Fonts and the video library
  are bundled, so it works without internet.
- **Android app for phones and tablets** (`android/`): a small full-screen app that opens your LENTA server. Built without the Android
  SDK — the Dalvik code, the manifest and the signature are written by Python scripts in that folder.

## ❓ Questions

- **Is it free?** Yes, completely, for everyone. It is in the public domain. See [License](#-license).
- **Does it need internet?** Only for installing and for metadata, trailers and subtitle downloads.
  Playback at home works offline.
- **Does it replace Plex or Jellyfin?** It does the same job and can run next to them on the same media.

More in the [FAQ](docs/INSTALL.md#faq).

## 🤝 Contributing

Bug reports, ideas and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first,
and use the issue templates so we get the details needed to help.

## 📜 License

LENTA is free and unencumbered software released into the **public domain** under [the Unlicense](LICENSE).
Anyone may use, copy, change, share or build on it, for any purpose, without asking and without paying.
No copyright is claimed on LENTA's own code, artwork or documentation.
Bundled and downloaded third-party components keep their own licenses, listed in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

This product uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB. IMDb ratings come from the
[IMDb Non-Commercial Datasets](https://developer.imdb.com/non-commercial-datasets/), which IMDb allows for
personal, non-commercial use only: anyone using LENTA otherwise should switch IMDb ratings off (Settings ›
Metadata › About panel extras). The same goes for each online service: its data stays under its own terms. LENTA is not affiliated with Netflix, Plex, Jellyfin, IMDb, TMDB, Apple or any of
the services it can connect to. You are responsible for the media you add to it.
