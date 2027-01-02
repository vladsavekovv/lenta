# Changelog

## 1.41.3 — the film goes on after a short clip too

**After a YouTube clip of less than ten seconds, LENTA in the small window seemed not to go on at all.** Android counts LENTA's own sound
for ten seconds after a pause, and LENTA took that for the other app. It now tells the two apart, and plays on about a second and a half after
the other app is silent, however short the clip was. This needs **Android app 1.3.3**.

- Closing the small window while LENTA waits for the other app now ends the waiting: the film does not start later by itself.

## 1.41.2 — the film goes on by itself when the other app is done

**With a film in the small window on an Android phone, LENTA now plays on when YouTube is paused or closed.** Since 1.41.1 it waited for
you to press play. Android never tells an app that another one has finished, so LENTA listens whether anything else can be heard: after a
second and a half of silence the film goes on. It does not in the short gap between two clips, during a call, or when you paused the film
yourself. A live channel in the small window does the same. This needs **Android app 1.3.2**.

- **The app can be downloaded from inside the app**, under *Settings › LENTA app*. The button was only there when LENTA was open in a browser.

## 1.41.1 — another app on the phone keeps the sound it takes

**With a film in the small window on an Android phone, YouTube stopped again as soon as it started.** The phone paused LENTA, as it
should, and half a second later LENTA played on and took the sound back. LENTA starts again after a pause nobody asked for, which is
right on a television that stops by itself, but not when another app has taken the sound. In the small window it now stays paused
until you press play.

- **The small window has a button for play and pause.** Android showed only the one that closes it. This needs **Android app 1.3.1**
  (`web/download/lenta.apk`, installs over the older one).
- **Pause is in the bar under the film on phones and tablets**, beside Stop. Until now it was only on the picture, and Stop alone in the bar
  looked like the only choice.

## 1.41.0 — the phone app reaches to the top of the screen

**In the Android app the bar with the clock was a black strip above LENTA.** With the Netflix or HBO Max look on a phone the page now goes
on behind it: the colour of the film on Home runs up to the edge of the screen, and the clock and the battery stand on it. When
you scroll, the top turns black as the header does, so nothing runs through the clock.

- This needs **Android app 1.3.0** (`web/download/lenta.apk`, installs over 1.2.0). With an older app, in a browser, held sideways
  and with the other themes, everything looks as before.
- The line with the menu in Settings now keeps clear of the clock and the camera on every phone.

## 1.40.2 — what LENTA has saved stays saved, and films go on sooner

**A change could be lost without a word when another program opened LENTA's database while LENTA was running**: a check
with `sqlite3`, a script, or LENTA's own tool for a forgotten password. LENTA said "saved", and from that moment wrote to a
file that had been deleted under it. What was watched, changed or added after that was gone at the next start.

The cause was the look LENTA takes every ten seconds at the disk its data is on, new in 1.38.5. It opened the database for
it, and closing it again gave up the lock that tells other programs LENTA is there. It now asks the disk itself and leaves
the database alone. A disk or NAS that goes away is noticed as before.

- If nothing but LENTA ever opened the database, nothing was lost.

**Some films took many seconds to go on in the middle.** In films made with "open groups" (many copies of Blu-rays) there are
places no browser can begin at. LENTA asks FFmpeg about the place first and converts the film from there, but newer versions of
FFmpeg never finished that answer. After four seconds LENTA took the place for a good one, the film did not start, and it had to
be started a second time. The answer now takes a fraction of a second.

## 1.40.1 — going back in a channel on a television

**On a television that plays channels with its own player, a channel watched back could jump eight seconds ahead and then
stop.** Such a player takes any list without an end for a broadcast and goes on near the end of it, and the past comes in
faster than it is watched. LENTA now shows it no more of the list than comes next. Computers and phones were not affected.

**A channel opened twice in quick succession could keep the provider's only place for forty seconds**, and the next channel
was refused with "gives LENTA 1 channel at a time" although nobody was watching. The first of the two is let go at once now.

## 1.40.0 — go back in a channel, up to 24 hours

**A television channel can be watched from any moment of the last day**, where the provider keeps it and says so in its list
(the "catch-up" of an M3U list). A small clock with an arrow marks those channels, on their tiles and in the guide.

### In the player
- **A bar for the programme that is on, with the time of day under it.** Press on it, or use back 10 and forward 30 seconds.
- **From the beginning**: the programme that is on starts again; pressed once more, the one before it. The other way there is
  Next programme.
- **LIVE says you are watching the present.** Behind it, the same place says how far behind, and a press goes back to live.
- **Pause for as long as you like.** After a minute the place at the provider is given back; Play goes on from where it stood.
- It is the same on a computer, a phone, in the small player and with a television's remote: ◀ and ▶ go back and forward, ▼ goes
  to the buttons.

### In the guide
- **What has already been on can be watched**: go Earlier, press a programme, From the beginning. The guide keeps the last day
  for this; until now it kept six hours.

### What stays as it was
- Channels from a tuner, and channels whose provider keeps nothing, look and work as before.
- Only LENTA talks to the provider. How the past is asked for stays on the server, as the address of the channel does.
- Watching the past takes the same place at the provider as watching live. If somebody else has it, LENTA says so.
- If the provider does not have the moment you asked for, LENTA says so and the channel goes on live.

## 1.39.0 — Video and Audio on a title's page, channels that appear sooner, and your own banner as it is

### What a film is made of, and its soundtrack, before it starts
- **Two buttons on a title's page, after Subtitles: Video and Audio.** Video says what the picture is, such as "1080p (HEVC
  Main)", with its size, colours, frames, bitrate and file, and lets you choose when a film is kept in two versions. Audio lists
  the soundtracks, such as "English (AAC 5.1)", with a tick at the one that plays. Press another and the film plays with it.
- **The soundtrack you pick is remembered**, for you alone and for that film; for a series, for the whole series. It counts
  before the language in Settings, and "Choose automatically again" takes it back. Picking it in the player is remembered too.
- On a series the two buttons are about the episode Play would start, and say which. They work on the phone and with a
  television's remote.

### Channels from the internet appear sooner
- A channel took three seconds longer than it had to: FFmpeg looked at three seconds of the broadcast before it began, and a
  broadcast comes no faster than it is shown. Half a second is enough; a channel for which it is not gets the longer look on
  its second try.
- The first pieces of a channel are half a second long instead of one, the graphics card no longer holds pictures back on the
  way in and out, and the page fetches its player while the channel starts, not after it.
- The log says how long each channel took, and how much of that was the provider.

### Your own picture behind a themed section
- **It was cut to one shape and blurred on purpose**, as the painted backgrounds are. Now it is shown whole and as sharp as it was
  sent. LENTA makes a small one larger and a very large one smaller, finds the part worth seeing and keeps that in view on a
  phone, and lays a light shade under the words only. A picture uploaded before has to be uploaded once more.

## 1.38.7 — films start at once again

**With 1.38.6 every film took about twenty seconds to start**, from the beginning as well. To find out whether a soundtrack
goes on to the end of a film, LENTA had the whole film read through, was stopped by its own time limit, and asked again the
next time. The same question now reads a few megabytes, is asked once per film, and never holds a film up for more than
three seconds, whatever the disk does.

## 1.38.6 — a film goes on whatever its soundtrack is like

**A film with a soundtrack added to it could stop with "Attempting to append to the audio SourceBuffer, but it does not
exist".** A browser makes room for sound only when a stream begins with some. A soundtrack that is empty for a while, that
lies far behind its picture in the file, or that ends before the film does leaves pieces with a picture only, and the film
stopped or never started. LENTA now reads the sound on its own, beside the picture, and fills what is missing with
silence. What is there stays exactly where it belongs.

**A film taken up again could show its picture and then stand still for some seconds.** The player was given a list with a
single piece in it and looked for more only ten seconds later. It hung on a tenth of a second whether that happened. Now
the first list is long enough to get going with.

## 1.38.5 — a film goes on where you left it, and LENTA survives a restart of the NAS

**Taking up a film in the middle could end in a black picture and a turning circle.** It was not the speed of the server.
LENTA asked FFmpeg to begin at one point of the film and FFmpeg began at the one before, up to ten seconds earlier: the
picture first, the sound only seconds later. From the very start of a film all was well, which is why it looked like bad
luck. Now picture and sound begin together, exactly where they should.

- Films made with "open groups" (many copies of Blu-rays) lost what a browser needs to read the picture. It is sent along.
- Some places in such films cannot be a beginning at all. LENTA finds that out first, and converts the film from there.
- And if a picture still does not come within a few seconds, the film is converted. Until now the same stream was built
  again, and failed again.
- The place in the film is found from its index instead of by reading fifteen seconds of it.

**When the disk with LENTA's data went away and came back, LENTA stayed broken until it was restarted by hand.** It kept
the files it had open on the old connection. Now a short break heals by itself, and after a longer one LENTA starts itself
anew as soon as the disk answers. Meanwhile the page says what is the matter and tries again on its own.

- The service no longer holds on to a network share that has been mounted again since.
- If the data folder is not there when the machine starts, LENTA waits for it.

## 1.38.4 — the guide comes back, and says so when it does not

**With an internet provider the guide could disappear.** One programme without a proper date was enough for LENTA to
throw the whole guide away. Now that one programme is left out and the rest is kept.

- The guide is always asked for right after the channel list. On its own, a provider may answer with an empty one.
- An empty guide no longer counts as a guide: what was known stays, and LENTA asks again after half an hour, not twelve.
- An update or a restart does not ask for it again when it has already come.
- The guide page and Settings › Live TV say what went wrong and when LENTA asks again.

## 1.38.3 — the menu of Settings moves under a finger again

**On a phone, the menu of Settings could not be scrolled**, so everything below the edge of the screen was out of reach.
It kept a rule from the sidebar on a computer: do not pass scrolling on to the page. Chrome used to ignore that where a
box has nothing to scroll itself, and since version 144 it does not. The Android app uses the Chrome of the phone, so it
came with an update of the phone and not of LENTA.

## 1.38.2 — what you start yourself is yours, and who is online

**Signing out in one browser signed you out in all of them.** Now it ends only the one you are in. Changing the password
still ends them all, which is what to do about a device that was lost.

**Channels on Home in your order.** Edit a section of channels and press Reorder: drag them, or choose *Most watched
first*, which goes on putting itself in order. What you Apply in these windows is saved; there is no second Save to press
on the page behind them.

**The activity pages keep themselves up to date, all of it together**, every five seconds. Only the box at the top did,
so it could say that somebody was watching while his own tile below said he never had. They also have a Back button.

**Activity shows who is online**: a green dot for somebody who has LENTA open, watching or not, and on which device; a
red one for somebody who has not, and when they were last here. An assistant that may read the activity sees it too.

**Activity said "Started by Jarvis" of a film opened by hand.** When Jarvis opens LENTA in a browser he leaves a mark in the
address, and it stays there for as long as the tab lives. The first film after every reload was put down to him. The mark
now counts once, for the film he opened. Wrong ones already in the history are put right when this version starts.

## 1.38.1 — Activity opens while a film is being converted

**The Activity page said "could not be read" while a film was playing**, when that film was being converted at its original
quality. It looked for a limit that "original" does not have. My activity and an assistant's "who is watching now" broke
the same way. What was watched meanwhile was written down all the same.

## 1.38.0 — Activity: who watched what, where, and how well it went

**A new page in Settings, Activity, for the administrator.** LENTA knew where each film was left and nothing else: not
how long anybody watched, nor on which screen, and Live TV left no trace. From now on it keeps a history of every user,
the administrator included, forever. The page shows what is on this minute, hours by day and by hour of the week, what
was watched most, on which screens, and how it was sent to them. Each user has a tile that opens their own page, down to
a single evening minute by minute: when the picture came, when it was paused, where it stood still.

**What counts is the time the picture moved**, not the time a film stood paused, and it is counted in the hour it was
watched in. It starts on the day this version is installed; what was watched before has no hours.

**How well it plays**: how long each device waits for a picture, where it stands still, which channels give trouble, what
did not start and why, and why the server had to convert.

**"Worth knowing"** says what nobody would go looking for: that at this pace a series ends in January, that a tablet has
everything converted, how many films nobody has ever opened. It is counted by rules on the server and sent nowhere.

**Every user has "My activity"**, with their own numbers and nobody else's. It says that the administrator can see them too.

**Assistants are in it.** What each key did, what worked, what did not and why, how many hours of watching it started,
and what it was asked for that LENTA could not find, with a button to teach it what was meant.

**An assistant can read it**, if its key is given the new right "Everybody's activity": who watched what and where, who is
watching now, and its own usage. Only on an administrator's account, only reading, and off until it is ticked. It can put
the page on a screen as well.

A history can be taken away as a table, and one user's can be deleted.

## 1.37.0 — Live TV for a voice assistant, and Back that goes back

**A channel is found by how its name sounds.** Most channels are written in Latin letters and said in Bulgarian, and of
29 names said that way LENTA found eleven. „Макс Спорт едно", „ейч би о" and „Нова Нюз" now find Max Sport 1, HBO and Nova
News, and „БНТ" is БНТ 1. A name that was found before is found as before; two that fit are both offered.

**"It's on" is said when it is on.** An assistant that opened a channel was told "done" as soon as the page was asked,
whether or not a picture came. It can now ask to be told when the channel plays, or why it does not: every address of the
provider is in use (and which channels are on), the channel is not coming, or this screen cannot show it.

**A search in the guide**, for "is there boxing tonight?": words in, a short list out, and how far the guide goes.

**How many channels can be on at once**, and how many are, so an assistant can say so before it is refused.

**Back after changing channel goes back to the page**, on a television as well. It went back through every channel you had
flipped past, and started each one again; "stop" from an assistant put the channel or film from before back on.

All of this is for assistant keys that may watch, and is listed in the capabilities. Nothing that was there has changed.

## 1.36.3 — channel logos you can see, a guide you can read from the sofa, and what is on

**Channel logos fill their tile.** Many come small, or set in a wide empty border, and stood there as small marks, some
off to one side. LENTA cuts the border away and draws every logo as large as its tile allows, on every page.

**What's on has a size slider of its own on a television**, beside Earlier and Now; ◀ ▶ move it. It starts at almost
twice the old size, and with larger letters fewer hours are shown, so that the names still fit. Each television keeps
its own; computers and phones have no such slider and look as they did.

**The bar under a channel says what is on**, until when, and what comes next, and changes when the programme does.

## 1.36.2 — internet channels that would not play on most screens

**Every internet channel is converted now, on the graphics card.** Most channels failed on my two Samsung televisions,
and some on the computer, while LENTA was receiving them. The provider's picture was passed on exactly as it came, and
screens are strict about that: a broadcast is joined in the middle and has breaks. Converted, every screen gets the
same plain picture. "Send the picture on as it comes" in the provider's menu turns this off. Without a graphics card
the picture is still passed on, and LENTA converts a channel by itself as soon as a screen says it cannot show it.

**The next channel is never refused because of the last one.** With one address, a channel that had failed was still
counted as being watched for up to forty seconds after Try again, and the next one was turned away.

**The message says whose fault it is.** "The provider stopped sending this channel" was also shown when the channel was
coming in and the screen could not show it.

Also: "Show what the stream is doing" in Settings › Live TV opens again. It had asked the wrong address since 1.19.0.

## 1.36.1 — "Add and read it" stopped with an error when the data folder is on a NAS

Adding a playlist in place of the tuner makes a backup of Live TV first, and on my server that failed with "database is
locked": the data folder is a Windows share, and the share refused the lock SQLite asks for on a new file. The backup is
made on the server's own disk now and carried over whole, and read back the same way. If a backup cannot be made, the
page says so in words and nothing is changed. The empty file the failed attempt left behind is ignored.

## 1.36.0 — Live TV from an internet provider, and nobody in the house known to it

**A channel list from an internet provider plays now.** LENTA could read such a list for a year and never play a channel
from it. Settings › Live TV › Add a playlist: paste the address the provider gave you, and leave "Put it in place of …"
ticked.

**There is one Live TV, and it shows one provider.** The new one takes the place of the old one: its channels, guide,
numbers and Home rows step aside and are kept. A backup is made first. "Use this one instead" brings the old one back
with one press, and a backup can be put back whole from the same page.

**Only the LENTA server speaks to the provider.** The channels, the logos and the guide come to your televisions, phones
and computers from LENTA, and from nowhere else; the provider sees one player, under the name of the program that
does the playing, however many are watching. The address you were given is a password: it is shown on no page, given to
no device and written in no log. Until now a channel's logo sent every device to the provider's own site.

**Each channel once, in its best quality.** Copies for slow lines, the ordinary picture where there is an HD one, 4K where
there is an HD one, adult channels and test channels start hidden; Settings can show any of them. The Live TV page can
show one kind of channel at a time — sport, films, documentaries — with the remote as well.

**As many channels at once as you have addresses**, one per line. Any number of people can watch the same channel on one.
When all are taken, LENTA says which channels are on. The provider is let go ten seconds after the last person leaves.

**A channel that breaks off comes back by itself.** LENTA asks for it again, and the picture goes on. A picture broken off
in the middle used to leave the player standing there, paused, on a channel LENTA was still receiving; that was so with
the tuner too.

Also: the channels on the Live TV page no longer stand on grey, and are larger on a television.

## 1.35.1 — libraries open at once on Samsung sets up to 2022, and three things put right there

**A library took nine seconds to open on my 2017 television**, and that was 1.35.0's doing. The engines of 2017 to 2022
get the height of a picture from a script, a moment after it is drawn; the new library page measured them before that,
took them for a sixth of their height, and drew six hundred films where sixty fill the screen. It asks for the
heights first now, that script no longer makes the television lay the page out again for every single picture, and
the pictures you are looking at are fetched before the ones below them. Home gains from it as well.

**The slider for the size of the pictures works with the remote.** ◀ ▶ change the size, ▲ ▼ leave it. A television keeps
its own size, on itself: a phone and a computer stay as they are. On the sets of 2017 and 2018 the slider could not have
changed anything even with a mouse; there it does now.

**"Show what the remote sends" is saved with Save**, like everything else on its page. It saved itself when it was ticked
and left Save grey; going to another page and back lit Save up, and pressing it then wrote the old answer back.

Also: the menu has the theme's own colour on the 2017 set, and closes as soon as something in it is chosen.

## 1.35.0 — televisions: you are never lost, and it is as quick at the end of a library as at the start

**You are never lost.** Back from a film landed at the top of Home, or at the first film of the library, however far
you had walked. It now brings you back to the very film, on the same spot of the screen, with the rows as you left
them; if the film has left its row meanwhile, to what took its place. Back on Home goes to the top first, and from
there asks before it leaves LENTA; one press used to close the app from five rows down.

**The menu is on the left on every television**, in every theme, one press of ◀ away from any row. It is a strip of
pictures until you go into it, and then says what everything is. Computers and phones keep the menu where it was.

**The player.** A film opens with nothing selected, so ◀ ▶ skip and OK pauses from the first press; it used to open on
"Minimize player". Skips add up: four presses of ▶ on a converted film asked the server four times for the same ten
seconds, and could even throw you back. Now they are forty seconds, asked for once. That goes for every device.

**Quick everywhere.** A library kept every title it had ever shown on the page, and Home drew all of its rows and
pictures at once. A television now draws what is near the screen and lets go of the rest, and the sets of 2017 to
2021 fetch a picture only when it is about to be seen. LENTA also sends its pages compressed, a third of the size.

**When something is slow or away.** What you pressed shows it at once, and presses no longer walk the page you are
leaving. If the server restarts, the television goes on by itself as soon as it answers, instead of standing on
"This page didn't load" until somebody finds Reload. The last picture of a themed section is no longer cut by the edge
of the screen. And a film the television did not really start is started again on every kind of browser.

## 1.34.0 — a themed section in your own order, with your own titles

Adding a title of your own to a themed section was a search field far down the dialog, and easy to miss; and the order
was LENTA's, whatever you thought of it. **Add titles** now stands under the films: it opens your libraries, you choose
one, and its titles are there as small posters. Press one and it is in, press it again and it is out. Every library is
offered, and what else fits but had no room on Home. And the films can be **dragged** into the order you want: with
the mouse, with a finger held on one for a moment, or by pressing one and then the place it should go, which is how it
works from a television's remote. Home and Explore All keep that order. "Back to LENTA's order" undoes it.

## 1.33.0 — a search that understands you, and themed sections on Home

**Search.** It compared the letters you typed with the letters of a title, and nothing else. One wrong letter
found nothing; so did words in another order, a director, a genre, or a year. It now takes words in any order
and looks for them in titles (Bulgarian ones too), people, genres, years, topics and descriptions, so "nolan
space", "80s horror", "hanks war" and "умирай трудно" find what they should. A misspelled word is put right,
and the page says so. The plain answer comes first and large, with its Play button; everything else says why it is
there. Filters for films, shows and what you haven't watched; before you type, your recent searches, the
genres and the people you have most of. Everything the old search found, it still finds.

**Themed sections.** Home can have wide bands with their own soft background: Christmas, Halloween, Easter,
Valentine's Day, New Year, or one of your own. Settings › Home screen › New themed section. LENTA fills it by
rules — what the films are about, their genres, their names — or you choose the titles, or both: take out what
doesn't belong, add what does, and see the result as you go. A section of your own takes plain words: "World War
II films", "boxing", "80s action". Twelve titles at most on Home, all of them under Explore All. A holiday can
come and go by itself (Easter is the Orthodox one, worked out for each year), show between two dates, or stay all
year. The background can be a picture of yours. The blur is in the picture and not done by the browser, so
televisions draw it for nothing.

Also: on a phone, short pages no longer start a finger's width too low, and the buttons at the foot of a dialog no longer
let the text behind them show through.

## 1.32.3 — "next" from Jarvis no longer leaves films running, and a stopped stream says why

Asking Jarvis for the next film left the last one converting on the server for another minute and a half,
one per film — three at once on the graphics card by the time I had said "next" three times. Jarvis opens
a film by loading the page at a new address, and a page that was reloaded or replaced told the server the
film had stopped but never stopped the stream; only the server's clean-up caught it later. Leaving the page
now ends its stream at once.

The Terminator at 1:05:40 stops with "The stream stopped" every time, and nothing said why: the server had
made every piece without an error and the browser's console was empty. The player now names what it gave
up on — in the message itself and in the console — so the next time it happens the reason is on screen.

The page's security policy also stopped the player from doing its stream work in the background (three
red lines in the console for every film), so that work was done on the page itself. It is allowed now.

## 1.32.2 — a paused film starts again where it stood, and the carousel arrows stay

Pausing a film and pressing play often meant a spinner, then "Try again", and sometimes several presses
of it. The server stops converting once it is far enough ahead of you — but a paused player keeps asking
for the list of pieces every few seconds, and every one of those requests started the conversion up
again. So during a pause the rest of the film was converted, the conversion finished and was cleared a
minute and a half later, and play had to start a brand new one from the middle of the film, which is the
step that kept failing. The conversion now stays where it stood for as long as the film is paused, and
play simply carries on with it.

With the mini player open, the left and right arrows on Home's rows were gone. The mini player rewrote its
clock in the page every frame, and the rows only re-check whether there is more to scroll after the page
has been still for a moment — which, with a film playing, it never was. The clock is now written once a
second, and the rows' check is no longer put off by it.

## 1.32.1 — the preview at its normal size, and the country limit made strict

The preview pop-up on Out Now was enormous — about 790 px wide at my zoom. 1.31.2 sized it from the zoom
slider instead of the way the rest of LENTA does, so the larger the tiles, the larger the preview. Every
preview is now the size it has over a tile in a Home row, the main screen — about 600 px at a 1920 px window —
on every page, over posters or wide pictures, at any zoom.

Out Now also still showed Indian and Nigerian films. The country limit now leaves out any title whose
country is not known, instead of letting it through; if TMDB will not filter by several countries at once
it is asked plainly and every title is checked against its own country; and the journal says how many
titles each refresh kept and left out (`Out Now movie out: kept …, left out …`). The Country menu is now
just All countries, USA, Canada and Europe.

## 1.32.0 — Out Now from the USA, Canada and Europe, by country

Out Now and Coming soon took whatever was popular on TMDB anywhere in the world, so the lists filled up
with Indian, Korean, Chinese and Turkish releases I will never watch, and there was no way to narrow them
by where a film comes from.

- The fetch itself now asks TMDB only for titles whose country of origin is the **USA, Canada or a
  European country** (the EU, the UK, Ireland, Norway, Switzerland, Iceland, the Balkans and the small
  states). Russia, Belarus, Turkey, Ukraine and Moldova are left out. Everything else is not fetched,
  not stored and not shown. A co-production counts when any of its countries is one of these.
- A **Country** menu on Out Now: all countries, the USA, Canada, the USA and Canada, Europe, or any one
  European country the list has. The choice stays in the address, like the other filters.
- A film's country is read from its own details together with its IMDb id — one call instead of the one
  before — and kept for a month, so the daily refresh asks only about films new to it.
- A list stored by an older version is fetched again as soon as this one starts, so nothing from
  elsewhere lingers.
- For Jarvis: `country=` on `/api/outnow` (codes, or `europe` / `america`), each title's `countries`
  for a titles key, and capabilities `out_now` version 4.

## 1.31.2 — one preview size for every title

The pop-up that opens when you rest the pointer on a title grew from the width of the tile underneath it.
Over a poster that is half the size it has over a wide picture, so Out Now — all posters since 1.31.1 —
and any library drawn as posters showed a cramped little preview (274 px wide at 1920 px, against 513 px
in a library drawn wide). Near the left edge it was also squeezed rather than moved, so the first column's
preview was smaller than the rest. Every preview is now the size a library drawn wide gives it, wherever
the title sits and whatever shape its tile is, and the same height whether or not there is a Play button
or a rating to show.

## 1.31.1 — Out Now in posters

Out Now showed its titles as wide background pictures whenever the artwork setting asked for wide ones,
which for a list of new releases means a still from the film instead of the poster that says what it
is. The Out Now page now always shows posters. Library pages, Home and My list still follow the setting.

## 1.31.0 — subtitles from a file

There was no way to add subtitles by hand. A film had the ones that came inside it or beside it, and
whatever OpenSubtitles had — and when OpenSubtitles had nothing in Bulgarian, which is often, the file you
had found yourself on a Bulgarian site could not be used at all.

Now the Subtitles dialog on a title page has **Add from a file**, and the player's subtitle menu has
**Upload…**. Send one subtitle file (.srt, .vtt, .ass, .ssa or MicroDVD/SubViewer .sub) or an archive of
them — **.zip, .rar or .7z**, the way those sites hand them out.

- The language is read from each file's name where it says one (`Film.2024.bg.srt`, `Film [Bulgarian].srt`,
  `film.bul.sdh.srt`); otherwise the language you chose is used. A title word is not taken for a code —
  `It.Follows.srt` is not Italian.
- A season's .zip opened on an episode keeps only that episode's file and says which ones it left out.
- Windows-1251 Cyrillic arrives readable, as with downloads.
- A MicroDVD .sub counts frames, not seconds. It is now played at the film's own frame rate (unless the
  file states one), so a 25 fps film no longer drifts four per cent out of step. FFmpeg also could not
  recognise a short MicroDVD file on its own; it is now told what it is.
- RAR (4 and 5) and 7z are opened by libarchive, a system library the installer now adds
  (`libarchive13t64` on Ubuntu 24.04) and the container image carries. LENTA reads it directly, so there
  is no new Python package and no `unrar`. Without it, .zip still works and a RAR is refused with that said.
- The same file twice is added once. Picture-based (VobSub) .sub files and password-protected archives
  are named in the answer and left out.
- An uploaded track behaves like a downloaded one: it can be chosen, it counts as "already there" for the
  automatic search, and Remove deletes it. A viewer can upload to the libraries he can see and remove his
  own uploads. No assistant key can upload.
- Not offered on a television, which has no file to pick.

## 1.30.0 — one title, any time, with the date as it is today

Jarvis could only read Out Now as lists, so "when is Dune 3 coming out?" went to the web. A title that
left the lists couldn't be asked about at all. And a title kept on My list never had its release date
updated, so a film whose release moved showed the old date.

- A title on My list, edited or marked watched now has its release date checked every day, along with
  everything else.
- Search Out Now and Coming soon by name. "Dune 3" finds "Dune: Part Three". Numerals, number words and
  Cyrillic spellings match too.
- Any film or series can be looked up by its TMDB id, whether it is on a list or not. The date is never
  more than a day old, and the answer says when it was checked.
- A film's page shows its cinema and digital dates for your own region, next to TMDB's first date
  anywhere.
- When a title is already in your library, its page says so and links to it.
- Out Now sorted by popularity gives each title its place (#1, #2…), as Coming soon does. The sort was
  labelled "Most watched", which was wrong. It is TMDB popularity (votes, page views, watchlists), not
  viewing figures, so it is now "Most popular".
- A new assistant key could show "never used" for a minute after it had been used, if it took the
  number of a key that had been deleted.
- Jarvis gets all of this and still only reads: nothing it asks for is stored or changed on the server.

## 1.29.1 — a long menu could not be scrolled

On a film with many subtitle tracks, the subtitle menu ran off the bottom of the screen and there was no
way to scroll to the tracks below the edge, with the mouse wheel, by dragging or with the TV remote.

- A menu is never taller than the window now. A long one scrolls inside itself, and the page behind it
  stays still.
- On a television the remote reaches the last entry and keeps it on screen.

## 1.29.0 — what is coming, most anticipated first

Out Now only looked back. I wanted to see what is coming as well: not every film due next year, but the
ones people are waiting for. And asking Jarvis for "new horror films this month" or a link to IMDb
needed data LENTA did not give it.

- Out Now has a switch: **Out now | Coming soon**. Coming soon shows the films and series due in the
  next year that are not on the server, the most anticipated first. TMDB has no "most anticipated"
  list, so this uses its popularity, which for an unreleased film comes from people looking it up and
  adding it to watchlists. Each title shows its place, e.g. "#3 most anticipated". Series count when
  they premiere or start a new season.
- Coming soon works like Out Now: the same tiles, preview, My list, Watched, editing and filters, plus
  sorting by soonest.
- Every title has its IMDb id, and the title page has an "On IMDb" button.
- Jarvis can ask for Coming soon (most anticipated first, with each title's place), filter by one or
  more genres, get genres and the IMDb id on every title, and show Coming soon on a TV.

## 1.28.1 — a long pause ended the film

If I paused a film for a while and then pressed play, it played what it had buffered and then stopped
with "The stream stopped". After a minute and a half with nothing asked of it, the server stops the
conversion to free the graphics card, and on resume the player went on asking the stopped conversion
for more.

- After a pause, the player checks the conversion is still there. If it is not, the stream is built
  again from the moment it stood at, before the buffer runs out.
- If a stream breaks for any other reason, it is rebuilt from where it was instead of stopping. Only a
  stream that cannot be rebuilt still shows the message.
- The server still frees the graphics card during a long pause.

## 1.28.0 — Out Now tiles work like every other tile

The Out Now tiles were pictures and nothing more: no preview when I pointed at one, no trailer, no way
to fix a wrong name or poster, no My list, no Watched, and none of the filters a library has.

- Pointing at an Out Now tile opens the same preview as any other title, with the trailer playing
  behind it, My list, Watched and the ⌄ menu (More info, Mark as watched, Edit metadata, Refresh
  Metadata, Fix match).
- The pencil and ⋮ are on the tiles, and the metadata editor is the same one: every field, the poster,
  background and logo, the trailer, all with locks. What I change stays through the daily refresh.
- The title page has My list, Watched and the ⋮ menu too.
- Out Now has a library's toolbar: genre, year, watch status (including "On My list"), sort (newest
  released, most watched, title, year, rating) and the size slider, beside All / Movies / Series.
- My list shows what I put on it from Out Now, marked "Not on the server yet", even after it drops off
  the month.
- When the film or series lands in a library, My list, Watched and my edits move onto it, and Out Now
  stops listing it. Edits arrive locked, so a refresh keeps them.
- A series now carries the year it started, as series do everywhere else in LENTA.

## 1.27.1 — Jarvis can use Out Now

Out Now was closed to Jarvis, so "what came out this week?" had no answer by voice, and Jarvis could not
put the page on the TV.

- Jarvis can read the Out Now list. With a key that has "Titles and details" ticked it gets the titles,
  years and pictures, and each title's description, cast and runtime; any other key gets only how many,
  which dates, and why each one is listed (new film, new series or a new season).
- It can ask for just the last few days ("this week") and for films or series only.
- It can open Out Now, or one title from it, on any of my devices, the same way it opens a library.
- Nothing about the page itself changed.

## 1.27.0 — Out Now: what has just come out that I do not have

There was nowhere in LENTA to see what has just been released. "Recently added" and my own New Movies
library only show what is already on the server, which is the opposite of what I wanted to know.

- **Out Now** is a new entry in the menu, right after My list. It shows films and series that came out in
  the last month and that are not on this server, newest first, with the same thumbnails as everything
  else and All / Movies / Series at the top.
- A film counts from its earliest release, cinema included. A series counts when it premieres and when a
  new season starts. A series I already have appears only for a season I do not have yet.
- Anything I own is left out, and a film disappears from Out Now the day it lands in a library.
- The list comes from TMDB with my own key, once a day in the background, so the page never waits on
  the internet. The month is taken most-watched first, so it is real releases rather than every short
  with no poster. Languages I ticked off for the streaming rows are left out here too.
- Opening a title shows its description, cast, runtime, the trailer and a link to its TMDB page.
- It is on the phone (a chip at the top) and on every television build. An assistant key cannot read it.

## 1.26.14 — the film stood paused on the living room TV

Jarvis started a film on the living room TV right after LENTA's TV app had been restarted, and it stood
paused. A second start did nothing, two play commands both answered "ok" while it stayed paused, and
LENTA reported "playing" over a picture that was standing still. A film must never be paused unless I
paused it.

- A request to play now means playing. LENTA starts the film and checks that it is moving. If it is not,
  LENTA rebuilds the stream where it stood and checks again. "Done" means the picture moves; if it
  really cannot be made to move, the answer is "failed, stalled", never "ok".
- Opening the film that is already on the screen, put back paused after a restart or paused meanwhile,
  now plays it. It used to only open it out to full screen, and a second request did nothing at all.
- A pause nobody asked for (the TV or browser doing it, or a start the TV ignored) is answered by starting
  the film again. Pauses that I make, by button, remote or Jarvis, stay as they are, including the start
  check, which used to restart a film I had paused in its first twenty seconds.
- "Playing" is only reported while the position actually moves, and each device now says who paused the
  film (me, Jarvis, the restart, or the device itself), so a paused film can always be explained.

## 1.26.13 — "what did I watch lately?" had no answer

I asked Jarvis which TV series I had watched recently, and it went to YouTube, because LENTA had no way
to tell it.

- LENTA now gives an assistant key the account's own watch history: the newest films and episodes,
  how far in, finished or not, when, and on which device. Titles come only with a key that has the
  titles scope, as everywhere else. It is plain data for Jarvis to show and speak in its own way;
  LENTA is not embedded in anyone's page and still refuses to be.
- Each device's name (Settings › Media pages) is now kept with what was watched on it. Anything
  watched before this version shows no device.

## 1.26.12 — the living room TV said "failed" but switched the audio

I asked Jarvis to change the film to English. It did, but the television answered "failed", with no
reason, so Jarvis told me it couldn't.

- The 2017 Samsung set's browser does not return anything from starting a video, where every newer
  browser returns a promise, and LENTA's player expected one. So right after a new audio track (or
  quality) had started on that set, the player stumbled and reported a failure. It now handles that
  set's browser the way it handles newer ones, so the switch reports done. The same stumble followed
  about twenty other places that start playback on that set, and none of them can trip any more.
- A command that fails now always says why: the film has no such track ("not_listed"), nothing is
  playing there ("not_playing"), or something went wrong on that screen ("error").

## 1.26.11 — „тенес и уиски" started Dirty Dancing

I asked Jarvis for the song *Tennessee Whiskey* and LENTA started Dirty Dancing on the living room
television. 1.26.10's sound matching compared what I said against every title a film has in every
language, and accepted the sounds anywhere inside a longer name. Two short sounds were enough to hit
something among dozens of foreign titles.

- A name said in Bulgarian sounds now has to sound like a film's whole title, and only its own title
  and original title count, not its translations. Everything 1.26.10 found by sound is still found.
- "Terminator 2" no longer ties with *Class of 1999 II*: another film's translated title cannot compete
  with a film's real one. Translations are used only when no film matches by its own title, so a
  Bulgarian name like „Хищникът" still finds its film.

## 1.26.10 — „Биг Бенг Теори" found nothing

I say English titles the way they sound. „Пусни ми Биг Бенг Теори сезон 4 епизод 5" found nothing,
while "The Big Bang Theory" found it at once, so Jarvis had to ask Claude to translate one name before
LENTA could start the episode.

- When the words are Cyrillic and nothing matches them as written, LENTA now compares how they sound:
  „Биг Бенг Теори", „Брейкинг Бед", „Гейм ъф Тронс", „Годфадър", „Пълп Фикшън" and the like find their
  titles, with the season and episode as before.
- Names that sound alike („Хийт": Heat or Hit) are answered as a question with both, never a guess. The
  answer says `by_sound: true` when the match was by sound, so Jarvis can ask before starting it.
- Anything that matched before matches exactly as before — „Хищникът", „Терминатор", English names.

## 1.26.9 — OpenSubtitles said "Invalid token" until LENTA was restarted

On 16 Nov subtitles stopped downloading, and Settings › Subtitles › Test said "Invalid token". It was not
the daily limit — 13 of the day's 20 downloads were still left. OpenSubtitles had dropped LENTA's sign-in
long before it said it would, and LENTA kept the sign-in for 20 hours, so it went on offering the dead one
on every request until the service was restarted.

- When OpenSubtitles refuses the sign-in, LENTA forgets it, signs in again once and carries on. If signing
  in again fails, the download goes ahead without the account, as it always has when signing in fails.
- Test now signs in afresh each time it is pressed, so it shows the account as it is now, not as it was
  when LENTA last signed in.
- The daily limit, a refused API key and a wrong password are reported exactly as before.

## 1.26.8 — "try other subtitles"

The Bulgarian subtitles on an episode were out of step with the picture, and I asked Jarvis to try others.
It could only switch the same ones on again. LENTA's own Search online… lists more, so it should be able
to go through them, and say when there are none left.

- `subtitles` takes `search: "next"`: the best result online that has not yet been downloaded for this
  file — by anyone, including ones I picked by hand — is downloaded and switched on, and the answer says
  which it was ("the 3rd of 5"). When every one has been tried it says so (`none_left`) and leaves the
  last one on. Each one uses one of the day's OpenSubtitles downloads.
- `search: "previous"` goes back to the subtitles downloaded before the ones that are on, and `choose: 2`
  picks the second one downloaded — "the first one was better". Nothing is fetched for either.
- Everything that worked before answers as it did.

## 1.26.7 — "set Bulgarian subtitles" failed without saying why

With 1.26.6 installed, asking Jarvis for Bulgarian subtitles on an episode ended in "failed" with no reason,
twice. Two things could cause it, and both are fixed:

- A language written another way ("BG", "bul") was not recognised by the player, though the server knew
  it was Bulgarian. The server now writes the language the way the player does before sending it, for
  subtitles and audio alike.
- A track the server had, but the open page did not yet know about (downloaded elsewhere after the page
  loaded the episode), made the online search answer "you already have it" and stop there. The player now
  reads the list again and switches that track on.
- An online search that fails now always says why.

## 1.26.6 — "set Bulgarian subtitles" finds them online when the film has none

I asked Jarvis for Bulgarian subtitles on an episode that only had English. LENTA's own player can fetch
them (Subtitles › Search online… › Download), but Jarvis could only choose from the tracks already there,
so it said the film had none.

- The player command `subtitles` takes `search: "online"`. If the language is already on offer it is
  simply chosen, as before. If not, the player searches and downloads it, exactly as Search online… does,
  taking the best result first (an exact match for the file, then not machine-translated, then the most
  downloaded), and switches it on.
- The answer says what happened: done, with how many people had downloaded those subtitles and whether
  they match the file exactly; or failed, with the reason — nothing found in that language, online
  subtitles switched off, the day's OpenSubtitles download limit reached, the key refused, or the service
  not answering.
- Without `search`, `subtitles` behaves exactly as before.

## 1.26.5 — a list Jarvis opens appears on whatever I am watching on

1.26.4 let a library link narrow by years and by date added, but a list could only reach a screen where
Jarvis opened a browser tab itself. Jarvis could start a film on the television or the phone, not show
me a page there. LENTA does not tell devices apart: what it plays, shows or reaches, every device does.

- The player command `open` now also takes `page`, a LENTA link (Home, a library with its sort, genre,
  watch filter, years and days, a title, search, or the numbered pick list). It is shown on the device it
  is sent to: a computer, a phone, or a television of any year.
- A film playing there goes to the mini player and carries on, instead of being stopped by the list.
- The link is checked before it is sent: only LENTA's own pages and the options each one reads, and
  only a library or title the account can see. Anything else is refused with the reason.

Opening a film, a channel or photos works exactly as before.

## 1.26.4 — "show me the 1980s films" and "what was added this month"

I asked Jarvis to open LENTA and show me the films from one decade, and then everything added in the last
month. It had to say it could not: a library page could be sorted by year or by date added, but not cut
down to a range of years or to the last few weeks, and Jarvis never sees titles, so the list has to be
LENTA's own page.

- A library link now takes `year_from`, `year_to` and `added_days`, alongside `sort`, `genre` and
  `filter` — for example `#/library/1?year_from=1980&year_to=1989&sort=year` or
  `#/library/1?added_days=30`. The heading says what the list is narrowed by ("1980–1989", "added in the
  last 30 days") with a **Show all** link back. A value that makes no sense is ignored, not an error.
- `/api/find` takes `added_days` too, so Jarvis can say how many titles came in this month before it
  opens the page, or play one of them at random. A show counts from its newest episode, the same date
  "Recently added" sorts by.
- `/api/capabilities` lists which link parameters this LENTA reads, so Jarvis uses them only where they
  exist.

Every link and request that worked before shows exactly what it showed.

## 1.26.3 — "any film from the 1980s, not boxing or animation"

I asked Jarvis for a film from the 1980s and got an animation; I said no animation and got Freddy vs.
Jason (2003). A random pick could only be narrowed by type, one genre or unwatched, so it came from the
whole library.

`/api/find` now also takes:

- `year_from` / `year_to` — a film's release year, a show's first air year. A title whose year is not
  known is left out when a range is asked.
- `no_genre` — genres to leave out (Bulgarian words too). A title with no genres stays in.
- `library` / `no_library` — pick only from those libraries, or leave them out. Leaving my Boxing
  library out also leaves out a boxing film I keep in another library too.

Anything wrong is refused with the reason instead of being ignored: a genre no title has, a library that
does not exist or is not mine to see, years the wrong way round. Without the new parameters every answer
is exactly what it was.

## 1.26.2 — a slow command no longer silences the page

Jarvis asked for English subtitles on the PC. They appeared, but the command never reported back, and
half a minute later the PC dropped off the list of devices while the film played on. Each command ran
inside the page's check-in, so one that waited — subtitles the server prepares on demand, a picture
subtitle burned into a new stream, an audio or quality change — stopped every check-in after it.

- Commands now run beside the check-ins, which keep going every 2 seconds whatever a command is doing.
- A command being carried out says so: `running`, between `sent` and `done`.
- After 20 seconds a command is given up and reported `failed` with the reason `timeout`, and the second
  the film was at, so the outcome is always known.
- A pause sent while subtitles are still loading is done at once instead of waiting behind them.
- A check-in the server has not answered in 10 seconds is given up and tried again.

## 1.26.1 — typing in Settings on a phone

On a phone, tapping any text field in Settings brought the keyboard up and took it straight down again,
so nothing could be typed: the new device name, the server's name, the ports, the TMDB key — all sixteen
text fields in Settings blocks. On a tablet it worked.

On a phone Settings shows its blocks in one column, and every time the page changed size every block was
taken out and put back in the same place. Taking out the block holding the field took the focus with it —
and a keyboard coming up is itself a change of size. A block is now only moved when it is out of order.

## 1.26.0 — Jarvis and LENTA: a key that lasts, commands in a third of a second, and LENTA says what happens

Jarvis signed in to LENTA like a person, and since 1.19.0 **signing out on any browser signs the whole
account out** — Jarvis included, without a word. Its sign-in also died after 30 days. And a command
took about two seconds to reach the screen, because a page only collected commands on its next check-in.

**Assistant keys** (Settings › Server › Assistants). A key belongs to one program and one account.
Signing out and changing the password do not touch it; removing it does. It is shown once, when it is
made, and LENTA keeps only a hash. It is read only from the `Authorization` header. What it may do is
ticked when it is made, and **LENTA enforces that itself**:

- *Play and control* — find, start, pause, move between devices; ids only.
- *Titles and details* — titles, years, details, artwork and photos. Off unless ticked.
- *Watched and My list*.
- *Look after LENTA* — scans, metadata refreshes and the health summary (administrator accounts only).
- Never: deleting anything, users, permissions, settings or keys.

**More commands**, each doing exactly what the player's own button does: subtitles by language (or off),
audio by language, next episode, skip intro, volume, mute, small and full size, quality. `open` now also
takes a live channel or a photo album; `next` and `previous` step through photos. Each device reports
the audio and subtitle languages on offer and in use, whether an intro can be skipped right now,
whether there is a next episode, its volume, size and quality, and which photo is showing.

**Commands arrive in about 0.3 s instead of 2**: a page that is in front, or playing, listens for its
own commands and checks in the moment one is queued. The check-in every 2 seconds stays as it was and
still works if the stream does not (a proxy that holds it back, a tab in the background).

**LENTA says what happens** — `GET /api/events`, a stream: a device appears, goes or changes state; a
command's outcome; a film watched to the end; new titles after a scan (a new episode with its show);
a scan finished or failed. Reconnecting with the last id replays what was missed.

**Also new:**

```
GET /api/capabilities   this LENTA's version and what this key can use, feature by feature
GET /api/contract       the machine-readable contract both sides test against
GET /api/health         libraries, scans, free space, the encoder, errors in the last hour (admin)
GET /api/find?kind=channel&q=nova     a live channel by name ("Nova" is Nova TV, not Kino Nova)
GET /api/find?kind=photos&q=greece    a photo album by name
GET /api/people?name=…&unwatched=1    a person's films and shows you have not finished
```

- **A random pick is fast again.** Picking from Vlad's 1,900 films took about 35 seconds on the server;
  grouping duplicate copies compared every pair. Same result now, in milliseconds.
- Measured here, from sending a command to the page confirming it was done: 0.25–0.5 s for most,
  0.7 s for switching the audio track (the stream restarts at the same second). A new device reaches
  the event stream about 0.3 s after it first checks in.
- A person's own session and a key without *Titles and details* get exactly the ids-only answers of
  1.24.0 and 1.25.0. Nothing changes for anybody until a key is made.

## 1.25.0 — Move a film between devices: pause, resume, seek, stop and open from anywhere

Saying "move it to my tablet" to a voice assistant started the film on the tablet and left it **playing
on the phone**: nothing could reach a LENTA player to pause it. A player only reported itself every ten
seconds, from its drawing loop, so in a hidden tab or an app sent to the background it went quiet while
the film played on, and a paused one never spoke again.

Now every signed-in LENTA page checks in with the server on a timer of its own (every 2 seconds while
something plays, every 5 while nothing does) and takes commands meant for it:

```
GET  /api/now-playing                   → as before, plus "players": this account's devices
     [{device_id, kind, name, item_id, channel_id, state, position_s, duration_s, seen_s,
       last_command: {id, action, status, position_s}}]
POST /api/players/<device_id>/command   {"action": "pause|play|seek|stop|open", "position_s"?, "item_id"?}
     → {"command_id"}    (404 when that device is not connected)
```

- **A pause saves the position at once**, exactly like pressing pause, and the second it stopped at is
  reported back under `last_command`, so it can be carried to the next device.
- **`open` starts a title on any device where LENTA is open** — a browser, the phone or tablet app, or
  the TV app — and checks first that the account may play it. A show opens its next episode.
- A command nobody collects within 15 seconds expires, so a stale "pause" cannot reach a tab that wakes
  up an hour later. A device silent for 30 seconds drops off the list.
- **Name each device** in Settings › Media pages › This device ("Tablet", "Living room TV"). Until you
  do, it is called PC, Android phone, Android tablet or TV.
- Only your own account's devices, only ids, states and seconds — never a title.
- Measured here, from the command to the film reacting: pause about 1–2 s, resume under 1 s, seek and
  stop about 2 s, open on another device about 3 s including starting the stream. A browser tab that
  has been hidden and silent for over five minutes may take up to a minute: the browser slows its timers.


## 1.24.1 — Refresh metadata no longer clears the Home banner's trailers

Pressing **Refresh metadata** on a library quietly unticked *Show the trailer in the Home banner* on
every title in it, so the banner found nothing ticked and showed pictures only. A refresh rebuilds
each title's details from TMDB and kept only a fixed list of what was there before; the banner tick
was not on that list, and neither were trailer links pasted in by hand. TMDB never sends either, so
there was nothing to put back.

Both are now kept through a refresh. Titles unticked before 1.24.1 stay unticked: tick them again
once (Edit › General), and a later refresh will leave them alone.


## 1.24.0 — Starting a film by name, from another program

Another program on the network — a voice assistant, in the case that asked for it — could start a film
in LENTA only if it already knew the film's number, and the only way to find that number was to search
and read the answers: titles, overviews, genres and artwork. Everything LENTA shows about a title
beyond its file name comes from TMDB, and **TMDB's terms do not allow their content to be used with an
AI application**. So a program like that could not be given the search.

Now the server does the finding itself and answers with numbers only:

```
GET /api/find?q=<words>[&kind=film|show|any][&season=N&episode=N][&genre=…][&unwatched=1][&random=1][&exclude=1,2]
  → {"item_id", "kind", "show_id", "action", "matches", "ambiguous", "candidate_ids"}
GET /api/now-playing           → {"item_id", "state"}        your own account's, nobody else's
GET /api/items/<id>/playable   → {"playable", "item_id", "kind"}
#/pick?ids=12,34,56            a page showing those titles, numbered, that plays the one chosen
```

- **No title, name or genre is ever in those answers** — ids, counts and yes/no only. A test asks every
  one of them and fails on any word it was not told to expect.
- **Words are matched the way they are said.** "Rocky two", "Rocky II" and "Роки втора част" are one
  film; "Rocky" alone is the first film, not a sequel; a misheard long word still matches; a year
  narrows; "the original" picks the oldest of several. A show answers with the episode its Play button
  would start, or the season and episode asked for.
- **Titles in other languages.** LENTA now asks TMDB for each title's translations and keeps them,
  for matching on the server only — they are never sent to any page. They arrive as titles are
  refreshed, so a name in Bulgarian finds a film once its details have been fetched again.
- **One film kept twice is not a question**; two films of one name are, and come back as a list of
  numbers for `#/pick`.
- Every answer obeys the account's library permissions: a title in a library it cannot see is not
  found, not playable and not drawn.

**Fixed: switching films too quickly could put the first one into the second one's player.** Opening
film B while film A was still starting — which, on a conversion, can take several seconds — let A's
answer arrive into B's player, so A played instead, and the conversion started for B ran on the server
for nobody. The player now ignores an answer it is no longer waiting for, and tells the server to stop
that conversion straight away.

## 1.23.0 — Another app can start a film in the LENTA app

**Android app 1.2.0.** Until now the app could only be opened from its icon. Anything else on the phone
that wanted to start a film — a voice assistant asked to "play Dune", an automation — had no way in, and
the only thing it could do was send the phone's browser to the server's address, so the film opened in
Chrome instead of the app.

The app now answers a link of its own:

```
lenta://play/<title number>[?t=<seconds>]      lenta://play/live/<channel number>
```

sent as an Android `VIEW` intent. It opens that title on the server the app is already set up for, in
the app's own window and full screen, starting at `t` when there is one. If the app is already open it
plays it there rather than opening a second copy.

- **The link names a title, never a server.** The address comes from the app's own settings, so a link
  cannot send the app — and the sign-in it carries — anywhere else.
- **Only another app can send it, not a web page.** The link is not marked as one a browser may follow,
  and the app does not claim `http` links: the server's address is only known once the app is set up, so
  doing that would have meant claiming every web link on the phone.
- **Anything it does not understand is left alone** rather than guessed at: a title that is not a
  number, a path with more in it, another host. A `t` that is not a number of seconds is dropped and
  the title opens where it was left. With no server set up yet, the setup page opens as it always has.
- `tests/test_android_link.py` runs the app's hand-written instructions for the link, one by one,
  against 24 links, and fails on 1.22.0.

## 1.22.0 — Years of Plex history, brought across

Moving from Plex meant starting again: every film already seen showed as new, every series began at
its first episode, and every film left half way was back at the start. Plex knows all of it — what was
watched, where each film was stopped, how many times — and it now comes across.

It is a command, run once, on the machine that can read both databases:

```bash
python3 server/lenta/plex_import.py --plex-db /path/to/com.plexapp.plugins.library.db \
    --lenta-db /path/to/lenta.db --map "PlexName=lentaname"
```

It only shows what it would do until you add `--apply`. Each Plex account is named and given the LENTA
account it becomes; an account you do not name is left alone. Stop LENTA before applying.

- **A record goes to whichever LENTA title owns the same file**, because both servers usually read the
  same folders (`--path-map` when they see them under different names). A film renamed since is found
  by its TMDB number instead. A renamed episode is listed rather than guessed at.
- **LENTA always wins where it knows better.** A title already watched or started in LENTA more
  recently than in Plex keeps LENTA's record, so running it twice changes nothing the second time.
- **Nothing can be half done.** A copy of LENTA's database is taken first, and everything is written
  in one go or not at all. Plex's database is only ever read from a copy.
- **It tells you where LENTA groups things Plex keeps apart** — two shows whose names only differ after
  a " - ", or a folder of separate films taken for one film with several files. Those get the newest
  record, and the list is worth reading: it is a list of titles LENTA has merged.

## 1.21.4 — A scroll bar that belongs to the theme

The scroll bar was the one piece of LENTA that ignored which theme you were wearing: the browser's
default, chunky, grey, with a pale track beside it, the same in all seven.

It is slim now and wears the theme's own accent — red in Netflix, Max Blue in HBO Max, teal in Abyss
— and brightens to the full colour when you reach for it. The track is gone, so it takes ten pixels
where it used to take about fifteen. The Settings sidebar gets the same treatment rather than
keeping its own grey one, and televisions are unaffected: they have never drawn a scroll bar,
because the remote does the scrolling.

## 1.21.3 — The same film, properly this time

1.21.2 worked out that this graphics card cannot decode AV1 and stopped asking it to. It then handed
the job to a second command that asked the card to decode it anyway — so the film still did not play.
FFmpeg does not fall back to the processor on its own when that happens; it fails on every frame and
says so only in its own log.

A file the card has refused is now decoded on the processor, with the card still doing the encoding.
The playback panel says **CPU decode → CPU filters → NVENC** when that happens, so a film that makes
the processor work is no longer a mystery.

## 1.21.2 — Films that would not play

**The graphics card was being asked to do something it cannot.** An AV1 film sat on a black screen
and never started. LENTA decides whether the card can decode a file from a list of what this family
of cards supports in general — and AV1 decoding arrived in a later generation than the card fitted
here, so the list said yes and the card said nothing. It now asks once, remembers what it could not
do, and stops asking. **Settings › Dashboard › Detect hardware forgets it**, which is what to press
after changing the card.

**And the safety net was never reaching the ground.** There has always been a slower, surer way to
play a file when the fast way fails, but it only took over once FFmpeg had *given up* — and on a file
the card cannot decode FFmpeg keeps retrying for fifteen seconds or more. The player had stopped
waiting long before that, so the slower way never ran once. Anything that has produced no picture
after twelve seconds is now switched over regardless of what the player does, which also covers a
stall whose cause nobody has found yet.

**The quality menu no longer offers choices that change nothing.** Choosing 1080p for a film smaller
than 1080p did nothing — rightly, because there was nothing to re-encode — but the menu offered it
and the panel then reported "1080p" over a much smaller picture, which read as a broken encoder. The
menu now lists only the qualities that would really change the picture.

## 1.21.1 — Three things 1.21.0 got wrong on the phone

**"Recently added" is the badge you already know again.** 1.21.0 gave it the coloured tab along the
bottom edge that the Netflix tiles use. It is back to this theme's own dark pill in the top-left
corner, exactly as the web interface draws it — only smaller, because at its full size the words do
not fit across a phone-sized poster.

**The rows are no longer spaced far apart.** The gap between rows was set by the window's height in
one theme and its width in another, so the same phone layout came out airy in the HBO theme and tight
in the Netflix one. The phone layout now says it once, and both are tight.

**A streaming row showed giant service logos instead of posters.** On a phone, "Popular on Netflix"
and the rows like it painted the service's mark across the whole tile and hid the picture behind it.
This one was not new — it has been wrong in the Netflix theme since the phone layout was written, and
only came to light now that a second theme uses the same tiles.

## 1.21.0 — The HBO Max theme gets the phone layout

On a phone held upright, LENTA has a layout of its own: posters with no title repeated underneath, a
header carrying the page name and your libraries as chips, and a floating tab bar of four. It was
written for the Netflix theme and only that theme ever got it. **The HBO Max theme has it now too.**

Same tiles, same header, same tab bar — in HBO's own colours and its own light lettering, so it still
reads as the theme you chose rather than as Netflix in blue. **The Home banner is untouched**: HBO
keeps its own, with the trailer that plays on it, instead of the framed poster card the Netflix theme
shows on a phone.

Nothing changes on a tablet, on a desktop or on a television, and the other themes are as they were.

Also fixed: **the genre tile row was a few pixels out of line in the Netflix theme**, on every screen.
1.20.2 lined the row up by subtracting the page's own margin from it, which is exact when that margin
is a fixed width and is not when it is a percentage of the window — which is what the Netflix theme
uses and no other theme does. The row no longer subtracts anything; it just doesn't indent itself
twice. The heading above it was out by the same amount and is fixed with it.

## 1.20.3 — The genre tiles read better

Two things about how the row looks, both asked for after living with 1.20.2.

**The name on each tile is now a label in the middle of it**, in the same style as the "Recently
added" badge on a poster: a small rounded panel, uppercase, centred. It used to be large text along
the bottom-left edge. The picture behind it is dimmed evenly now rather than shaded towards the
bottom, which is where the old name needed something to sit on. On a television the label is set
larger, so it still reads from the sofa.

**And there is twice as much space between the row and the grid underneath it**, which was still
tighter than it should have been.

## 1.20.2 — Genre tiles: pick your own, and they line up now

Four things about the row of genre tiles 1.20.0 added, three of them wrong and one of them missing.

**It never appeared on a TV library.** The row simply was not there, with no error anywhere — the
lookup that fetches each tile's artwork needed a piece of information only a TV library asks for, and
without it the request failed. The page is built to carry on when the tiles cannot be fetched, which
is right, but it meant the failure was invisible. Films were unaffected.

**The tiles started a gutter in from everything else.** The row sits inside the page, which has
already indented its contents, and the row indented itself again — so the first tile and the heading
sat about fifty pixels to the right of the grid below them. They line up now, and there is proper
space between the tiles and the grid instead of the two touching.

**You can now choose the genres yourself, and put them in whatever order you like.** Settings ›
Libraries › Libraries sections has a **Choose** button per library: leave it on the most common
genres, as before, or name exactly the ones you want and arrange them with the arrows. A genre the
library has since lost is left out of the row rather than opening on nothing, and your choice is kept.

Also: a live TV library is no longer offered a row it could never have shown — it has channels rather
than titles. And **Save on that page stayed greyed after one press** until you left and came back; the
save itself had gone through, which is why it said nothing.

## 1.20.1 — The scrollbar stays put after you save an edit

Scroll a long way down a library, edit a title, press Save, and the page would wander about for
several seconds before settling — usually nowhere near where you had been. It has done that since the
beginning.

Saving redraws the page, because that is how the change shows. The redraw started the grid again from
the first sixty titles, so your position was suddenly past the end of a much shorter page; LENTA then
tried to put you back by scrolling down and waiting for the next sixty to load, and again, and again,
up to forty times. Scrolling is what makes the next titles load, so the hunt could not help being
visible — and the further down you were, the longer it went on.

It no longer throws away what was already there: a redraw asks for as many titles as were on screen,
in one go, so the page comes back the same height and your place is simply still there. Measured on a
library of 150 titles: the page used to end up nearly 2,000 pixels from where it started, and now does
not move at all.

## 1.20.0 — Browse a library by genre

A library grid is two thousand films in the order they arrived. Finding something **in a mood** means
knowing what you want before you start, and the genre dropdown in the toolbar asks you to.

A library can now show a row of **genre tiles** above its grid instead. The genres are the ones that
library has most of, so the row describes the shelf rather than listing every label TMDB has ever
attached to anything, and each tile wears the artwork of the best-rated title in it. Open one and you
get that genre with the **best rated first** — so the picture on the tile is the first thing behind it,
not a random still.

Switch it on per library in **Settings › Libraries › Libraries sections**, where you also choose how
many tiles each one shows. It is off until you do. Like the Home screen's shape, it belongs to whoever
set LENTA up: a library is one shelf for the whole house, so everyone who can see it sees the same row.

Small things that follow from it: the row is hidden once you are inside a genre, because there it would
be a way back out rather than a way in, and a genre carried by only a handful of titles does not get a
tile unless the library is small enough that it would otherwise show nothing.

## 1.19.3 — The trailers come back

1.19.0 told browsers to say nothing about where they had come from. That was meant to keep a stream
address out of other people's logs, and it did — but **YouTube decides whether an embed may play partly
on exactly that**, and with nothing to go on it started refusing videos that had played for years.

It refuses them with the same message it uses for a video the uploader really has blocked, so LENTA
believed it. Each refused video went on the sixty-day "doesn't play here" list, which is shared by every
title that uses it; the title's trailer was cleared and a replacement looked for; the replacement was
refused the same way; and the title was then marked as having looked recently and found nothing, which
stopped it looking again. An afternoon of browsing was enough to strip a library of working trailers.

**This release undoes it.** The skip list is emptied once on upgrade — every entry on it was written by
a browser that had been told to stay quiet — and every title left without a trailer is asked to look
again. You do not have to do anything; trailers reappear as you open titles. A video that genuinely is
blocked will go back on the list the first time it refuses, as it always did, and a trailer you chose by
hand was never touched by any of this.

The header itself now sends the site's address and nothing more — which is what YouTube wants, and is
not the part that needed protecting. A stream address with a token in it still never leaves.

## 1.19.2 — The container image builds again

1.19.0 included a one-line change to the build workflow that made the whole file invalid, so **every
container build since has failed** — 1.19.0 and 1.19.1 both, with no job even starting. The change was
tightening a permission that was already safe, on a line that did not need touching; it is reverted, and
a test now refuses to let that shape of line back in.

Nothing in LENTA itself changed. If you install from the tarball or the script this release does nothing
for you at all; if you pull the container image, this is the one that produces it.

## 1.19.1 — Theme music plays again

1.19.0 added a browser security policy and did not list the place theme music actually comes from, so
the browser refused to play it — with no error, no warning, nothing in the log, just silence where a
theme should have been. The same omission would have stopped an Apple TV trailer playing and left the
thumbnails blank in the trailer picker.

The policy now names exactly the hosts LENTA is willing to hand over in the first place — it checks
them before giving a browser an address — so the two can no longer disagree. If theme music was working
for you on 1.18.0 and stopped, this is why, and it is the whole of it.

## 1.19.0 — Security release

A security review of LENTA, and the fixes that came out of it. **Everyone should update**, and the
details are deliberately not listed here: every installation still running an older version would be
reading them too.

Three things change in a way you will notice, and none of them is a fault:

- **Signing out ends that account's sessions everywhere**, on every device. Sign in again where you
  want to stay signed in.
- **Repeated wrong passwords from the same address are made to wait** a few minutes. Get it right and
  the count clears immediately, so nobody in the house will meet this.
- **Live TV is a library like any other.** Someone who has not been given a live TV library no longer
  sees the channel list or the guide. Give them that library in Server admin › Users and they do.

Upgrading signs nobody out and needs no reinstall of the phone or television app. If you use the
Android app over HTTPS on your own network, installing LENTA's CA certificate on the phone
(`Settings › LENTA app`) is worth doing.

## 1.18.0 — Films that would not start

A film that never starts on the 2017 television has been open since 1.11, and it produces no error: the
picture simply never arrives. That turns out to be exactly what Samsung say happens. They publish how
hard a film each panel can decode — a **Full HD** set manages H.264 to **level 4.1 at 20 Mbps**, a **4K**
one to level 5.1 at 50–60 Mbps — and above that, in their words, "media with higher bit or frame rate
than specifications can cause video or audio playback to **stall**."

A stall is not an event. Nothing fires, so nothing recovered, and LENTA could not have seen it coming
anyway: it recorded a file's height and bitrate and nothing about how hard the stream is to decode.

So, four things:

**The numbers are stored.** Every file now keeps its profile, level, reference frames and frame rate.
ffprobe has been returning all four, in the same call already being made, since the first scan — they
were simply thrown away. An existing library is not rescanned to get them; they fill in as files are
touched, and until then they are unknown, which is treated as unknown rather than as easy.

**Settings asks which screen it is.** Settings › Playback, on a television: Don't know, Full HD, or 4K.
Nothing changes until you say, because no television will tell us — there is no API for it. Yours is in
Menu › Settings › Support › About This TV.

**A film above the ceiling is converted instead of handed over.** Including one that was only going to
be repackaged: a remux copies the picture through untouched, so it would stall in precisely the same
way. And the conversion now lands inside the ceiling too, which it did not before — asking for original
quality kept the source height, so a 4K film sent to a Full HD set was re-encoded at 4K and stalled
exactly as the original would have. One related oddity fixed on the way: the CPU encoder stamped every
film it made as level 5.1, even a straightforward 1080p one. A decoder reads that number, not the
stream, so a set that stops at 4.1 could refuse an easy film because of what the file claimed about
itself. It now says the level it actually needs.

**And if a film still does not start, it recovers by itself.** Twenty seconds of a direct play with no
picture and LENTA asks the server to repackage the file and tries again — which is what it has always
done when the browser *refuses* a file outright. A stall is the case it never noticed. The film starts a
few seconds late instead of not at all, whatever the reason, including a ceiling we have got wrong.

Honest about the limits: none of this can be tested on a television from here, and the ceilings are
Samsung's published numbers rather than something measured on his set. What is proven is that the right
comparison is made with the right numbers and that the fallback runs — `tests/test_decode_ceiling.py`,
40 of whose checks fail on 1.17.2.

## 1.17.2 — The TV app back to what works

The television app in 1.17.0 and 1.17.1 did not run. The LENTA splash appeared and then the set opened
**Samsung Internet** on LENTA's address. A Tizen TV web app does not load a remote origin into a frame;
the runtime hands it to the browser. Restoring `<tizen:allow-navigation>` in 1.17.1 changed nothing,
which is how we know the navigation permission was never the cause. The app is back to opening LENTA
directly, as it did in 1.16.0 and before.

What that costs, and it is what 1.17.0 was for: the remote's Play, Pause and Stop still do not reach
LENTA in the app, and the television still cannot decode a film itself. Both need the client to be on
the app's own origin, and that turns out to be blocked by something underneath:

**LENTA authenticates with a session cookie.** `api.js` sends `credentials: 'same-origin'`, so the
moment the client sits on the app's origin rather than the server's — in a frame, in a packaged bundle,
or by Samsung's documented way of loading the scripts across — it is talking to the server cross-origin,
no cookie is sent, and nothing signs in. That is the real reason Plex and Jellyfin can package their
clients and LENTA cannot: they use token auth. `auth.py` already accepts `?token=` as a fallback, so
the server half exists; the client has never needed it.

So a television app that can hold the device APIs needs token authentication first. That is the next
piece of work, and it is a proper one rather than an evening.

The research is kept rather than thrown away — `web/js/avplay.js` still holds what Samsung publish each
model year decodes and the ceilings above which they say it stalls, and `tests/test_tv_profile.py`
checks that lookup and records why it is dormant.

## 1.17.1 — The TV app opened a browser

1.17.0's app did not start on the television: it opened the set's own web browser on LENTA's address
instead. My mistake, and a specific one. `config.xml` carries a content-security-policy element, which
puts the runtime in **CSP mode**, and compliance requirement 0540 then refuses any navigation to an
external address that is not listed in `<tizen:allow-navigation>` — and **an iframe loading the server
is a navigation**. I had removed that element on the reasoning that navigating is what costs the app
its device APIs. Navigating the *top-level document* is what costs them, and the app stopped doing that
when it started framing the server instead of replacing itself with it. The element is back.

`access` and `allow-navigation` do different jobs and the app needs both: one permits the requests, the
other permits the navigation. The configuration file now says so at length, because the failure it
causes looks nothing like its cause.

The app also now says something when the frame never loads, rather than leaving a television showing a
blank screen — it cannot stop the set opening its browser, but it can name the reason for whoever is
looking at the screen rather than the configuration.

## 1.17.0 — The television plays the film itself

The TV app used to hand the set over to the server: it opened LENTA's address and that was the end of
its involvement. That cost more than it looked. Tizen refuses the device APIs to any page outside the
app's own origin, so once the set had navigated there was no `window.tizen` left — and `registerKeys()`
in the client had been failing silently inside a `try/catch` since the day it was written. **The
remote's Play, Pause, Stop, Rewind and Fast-forward have never reached LENTA in the app.** Nothing
said so, because there was nothing to say it: a key that is never delivered looks exactly like a key
that is ignored.

The app keeps its own origin now and shows LENTA in a frame instead. The server still serves the
client and the client still updates with the server — only the document it sits in has changed. What
that gets back:

- **The transport keys work.** Play, Pause, Stop, Rewind, Fast-forward and the channel keys are asked
  for and arrive. `MediaPlayPause` deliberately is not: taking a key takes it away from the
  television's own use of it, so the client borrows that one only while a film is open and hands it
  straight back, and Samsung's own playback overlay keeps working everywhere else.
- **The set says which television it is** — model, model code, panel and HDR. That matters because
  **no API anywhere reports what a television can decode**: `webapis.avplay.getCodecInfo()` reads a
  stream already open, and `tizen.systeminfo` has no codec keys at all. So LENTA asks which set it is
  and applies what Samsung publish for that model year.
- **And the television can decode the film itself** (Settings › Playback › Media pages). A Samsung set
  plays MKV, MPEG-TS, AVI, MOV, WMV, MPEG-2, VC-1, AC-3 and E-AC-3; its web engine admits to almost
  none of it, which is why the server has been converting files the set could have taken as they are.
  Handing playback to the set is what Plex do on these televisions. It also means **the audio track can
  be changed without converting anything**, which a `<video>` element cannot do at all — Plex's own
  documentation says only the default audio stream direct-plays on a Samsung set, so this goes one
  further than they do.

**It starts switched off**, and that is deliberate. It has never run anywhere: no amount of work at a
desk can play a film on a television, and the first set to try it will be the first thing that ever
has. If a film will not start, turn it off and it plays the way it did before. What *was* checked, and
is the only thing that could be, is that every call the app makes is real and made in a legal order —
`tests/test_tizen_bridge.py` drives it against a stub that refuses anything out of sequence the way the
real player does, which is the same trick that checked the Android app without a phone. It proves the
app never asks the set to do something it would reject. It cannot prove a film plays.

Also: Settings › About now reads out what this engine admits to playing and what the app could read
off the set, so one photograph answers both.

**30 test files, all pass.** `test_tizen_bridge.py` is new and goes red on 1.16.0.

## 1.16.0 — One Home screen, and a banner that stops when you scroll past it

Five things reported from using it, four of them faults and one of them a decision about who owns the
Home screen.

- **The banner's trailer came back after an edit.** Scrolled down Home, the trailer had gone quiet, as
  it should. Opening a tile's editor and pressing Save or Cancel brought the sound back — quieter than
  before, but there. The editor was not the cause: closing it redraws Home, a redraw builds a new
  trailer, and a trailer starts playing the instant it is made. What then decided whether it should be
  playing was only ever able to pause a trailer it had started itself — and this one it had not
  started. So it played on, off screen, for as long as you stayed there. On a trailer that is a video
  file that is silent; on a YouTube trailer it is audible, because the instructions that mute it and
  set its volume are messages into a frame that is not listening yet, and one sent too early is thrown
  away with no error of any kind. YouTube's own volume is what you hear. Both halves are fixed: the
  banner now drives the trailer to silence whether or not it thinks it started it, and the
  instructions to a YouTube trailer wait until it has answered, which is the only proof it is
  listening.
- **And the sound no longer follows the scroll.** It used to fade in proportion to how much of the
  banner was still on screen, which is why "stopped" and "very quiet" were hard to tell apart. It is
  full volume while the banner is in view and nothing when it is not: it fades out, stops, and goes on
  from the same moment when you scroll back up.
- **One Home screen, the owner's.** Every setting in LENTA was the signed-in person's own, the rows on
  Home included — their order, their names, the libraries the big banner draws from, how often it
  changes. So anyone could rearrange a Home screen of their own, which nobody wanted, and a viewer's
  Home bore no relation to the one the house had been shown. Those now come from whoever set the
  server up, and a viewer's Settings › Home screen offers the one thing that is really theirs: whether
  the banner's trailer has sound. (Which is also why **a viewer's trailer was always silent** — never
  having opened Settings, they had no settings at all, and fell through to "muted". They now hear what
  the administrator chose, and can still mute it.) Permission is unaffected: a row pointing at a
  library you cannot see comes up empty, and a row of live TV channels is not shown to someone without
  live TV.
- **Settings opens at the top.** Leaving Settings for Home and coming back opened whichever page you
  had been on last. That is a sensible thing to do with a long form and the wrong thing for a menu:
  the gear is one button, and pressing it should put you at the top of its own menu. It opens on
  Appearance now, for everybody, with no sub-menu left hanging open.
- **Settings › Dashboard, General and Network sometimes took seconds.** Four things, and only one of
  them is really a slow network. (a) The page asked for four things one after another although none of
  them needs the answer before it, so it could not appear until four round trips had finished in
  series; they go out together now. (b) It asked for the whole Dashboard and read two fields out of
  it — the rest counts every item and measures every library folder, and a folder on another machine
  makes that wait for the mount rather than the disk. (c) Describing the HTTPS certificate loaded and
  checked the certificate authority's private key off the disk on **every** request: 86 ms of the
  90 ms that page took, now kept and re-read only when the files change. (d) And the one that explains
  "above five seconds": the page asks the system for this machine's names, which does a reverse DNS
  lookup, and a network whose DNS server is slow or away makes that wait for the resolver's own
  timeout — five seconds is the usual one. That answer is now worked out once at start-up and kept, and
  no request ever waits for a new one.

**Three new tests** — `test_home_sound.py`, `test_viewer_home.py` and `test_admin_pages.py` — all three
checked against 1.15.1's code, where all three go red. **29 test files, all pass.**

One existing test was wrong and has been corrected rather than quietly adjusted. `test_tv_remote.py`
checks that holding an arrow down costs about what one press costs, and it was comparing a burst of
eight presses started from a card in a row against a single press measured from the hero's button,
where there are a dozen things to consider rather than a hundred. Measured properly, both from the same
card: one press asks the engine 102 questions, eight in one frame ask 104, and eight in frames of their
own ask 824 — one scroll against eight. The batching was never broken; the comparison was.

## 1.15.1 — The Android app, gone over properly

**Android app 1.1.5.** The app worked, and nothing was checking it. It is a WebView onto the server
built without the Android SDK — the Dalvik instructions are written out by hand — and the trouble with
that is not that it is badly made but that a mistake in it cannot be seen from a desk: there is no
console on a phone, and almost every fault looks the same from the sofa, which is a screen that does
nothing. So the whole thing was taken apart against a real `android.jar`.

The good news first: all **144 Android methods and fields the app names really exist**, every one of
its **22 overrides really overrides** something, the **APK rebuilds to the byte**, and all eight methods
of the JavaScript bridge carry a runtime-visible `@JavascriptInterface` — read back out of the dex. The
build is sound. What was wrong was round the edges:

- **The status and navigation bars were the wrong colour on a phone, in the Netflix theme.** The app
  paints those two bars to match the page, and it was being told `#141414` while the page went pure
  black — a grey band above the picture and below it. The theme has one background on a tablet and
  another on a phone, and the colour was being read before the app had decided which of the two it was
  showing. Rotating the phone did not repaint them at all. (This also fixes the browser's own
  theme colour, which had the same mistake.)
- **A crash in the WebView took the whole app with it.** If the part of Android that draws the page
  runs out of memory — not unusual part-way through a film on a phone — it dies, and an app that does
  not answer for that is killed outright: "LENTA keeps stopping", with nothing to read. The app now
  answers, and builds itself a fresh window. You lose your place in the film; you do not lose the app.
- **The setup page accepted addresses that were not addresses.** Typing `ftp://192.168.1.50` saved
  `http://ftp:8484` — the scheme mistaken for a machine name — and a bare `http://` saved
  `http://http:8484`. The app then said it could not reach the server, which is true and no help at
  all. It now says the address is wrong, which is the thing you need to know.
- **The download message was wrong on Android 8 and 9.** It said the file would be in Downloads. On
  those two versions the app deliberately puts it in its own folder instead, because the shared one
  needs a permission LENTA does not ask for. It now says where the file actually went.
- **Every cold start flashed grey.** The window is painted before the page has anything to show, in
  whatever colour the Android theme uses, and that is a mid grey. It is LENTA's near-black now, so
  opening the app is black all the way through.
- **Smaller things.** Changing Display size in Android's settings no longer throws the page away and
  reloads it. A page that goes full screen on top of LENTA's own full-screen player now gives the
  player its sideways lock back instead of leaving it stuck. A link written `HTTPS://` in capitals
  opens in the browser instead of being silently dropped. And the version number Android compares when
  deciding whether something is an update is now worked out from the app's own version rather than
  kept as a second number somebody has to remember to change.

**`tests/test_android.py` is new**, and it is the first test the app has ever had: it type-checks the
instructions, resolves every Android name and override against `tests/android-api.json` (generated from
a real android.jar by `android/api_facts.py`), rebuilds the APK and compares it byte for byte with the
one being served, reads the manifest and the signature back, confirms the bridge is really exposed and
that everything the web client calls on it exists, and drives the setup page and the bar colours in a
browser. Five of its checks were tried against the old code first and each went red. 26 test files.

## 1.15.0 — A build for the televisions in the middle

1.14.0 established that a Samsung set is not one browser. This acts on it. There are now three builds
of the same client instead of two, and the sets from 2019 to 2022 — four of the six model years that
cannot run the normal one, and most of the Samsungs still in living rooms — get one made for them
rather than one made for a 2017 set and handed down.

- **2019–2022 sets get `web/legacy/mid.js` and `mid.css`.** Those engines are Chromium 63 to 85. They
  have had CSS grid, custom properties, sticky positioning, async functions, classes, destructuring
  and spread since before 2018, and they were being sent a file with every one of those rewritten away
  for the benefit of a 2017 set that cannot read them. The new build keeps the stylesheet's variables
  and its real grids — 800 duplicated declarations and 100 stand-in rules gone — and skips Babel
  altogether. **785 KB down to 665 KB**, and about 130 ms sooner to a usable page on a slowed
  processor. 2017 and 2018 sets keep what they had: `app.js` and `app.css` come out of the build
  byte-for-byte identical to 1.14.0's.
- **The page now chooses between three, and still never looks at the user agent.** The middle test is
  CSS grid, which arrived in Chromium 57, and object spread, which arrived in 60 — so a 2018 set (56)
  fails both halves and falls through to the oldest build, which is the one thing here that had to be
  right. `?legacy=1` forces the oldest on a normal browser and `?legacy=2` the middle one.
- **Settings › About names which of the three this device was given**, which is the first thing worth
  knowing about a television fault and the one thing a photograph of the screen could not otherwise say.
- **The tests follow the split.** Every model year from 2017 to 2026 is now run through the client it
  would really be given; each stylesheet is checked only against the engines that receive it; both
  built clients are run with their own engine's JavaScript deleted; and the three-way switch is tested
  by pretending to be each engine in turn and seeing where the page sends it. 25 test files, all passing.

## 1.14.0 — The televisions in between

LENTA has always had two clients: the normal one, and a second built for older TV engines. The second
was built for a 2017 Samsung set and tested on a 2017 Samsung set, and every television from 2018 to
2022 was handed the same thing and hoped for. They are not the same browser. Samsung's own table:
2017 is Chromium 47, 2018 is 56, 2019 is 63, 2020 is 69, 2021 is 76, 2022 is 85.

- **The Top 10 row was invisible on 2018 sets.** CSS grid arrived in Chromium 57, so a 2018 television
  is one version short of it — but it does have custom properties, which came in 49. That combination
  had never been tried. The stand-in LENTA uses for a grid gives every tile the width of its contents,
  and every part of a Top 10 tile is positioned on top of the picture rather than beside it, so there
  were no contents to measure: ten tiles, 199 pixels tall and none of them a single pixel wide. Where
  the highest-rated films should have been there was a blank stripe. A 2017 set escaped it by pure
  luck — the fallbacks it gets for having no custom properties happen to put the poster back in the
  ordinary flow. Those sets keep their plain posters; a 2018 set now gets the counting numbers and the
  widening tiles, the same as every set since.
- **A third off the startup on every set from 2017 to 2022.** The built client carried core-js whole —
  every polyfill it has, 433 of them, a quarter of a megabyte — when this client uses 54. A television
  had to read and compile all of it before the first picture could be drawn. It now ships the ones it
  actually uses. The file went from 682 KB to 555 KB, and on a processor slowed to something like a
  2017 set's the page became usable 1.8 seconds sooner.
- **Every model year is now tested, not just the one in the house.** Two new test files take the
  browser they are run in, delete from it everything a given television did not have — generated from
  MDN's compatibility data rather than from anyone's recollection — and run LENTA in the hole that
  leaves: every page a remote can reach, the player included. Ten model years, 2017 to 2026. The
  second takes the language away instead of the DOM, which is what makes the smaller core-js safe to
  ship: on an ordinary browser a missing polyfill is invisible, because the browser already has it.
  It caught one immediately that no amount of reading the source would have found.
- **The library grid is not slow after all.** It had been written down as the next thing to fix, on
  the grounds that one press of the remote measures every card on it where Home can rule out whole
  rows at a time. That is true, and it does not matter: timed on a slowed processor the grid answers a
  press in 61 ms and Home, measuring forty times less, takes 89 ms. Both are below the tenth of a
  second at which a remote stops feeling immediate. Nothing was changed, and the note saying it should
  be has been corrected.

## 1.13.2 — An idle server stops pretending to be busy

- **The hourly scan now stops when nothing has changed.** It always walked the libraries and always
  found the same files — that part was fine, and cost almost nothing. What was wrong is what it did
  afterwards, whether or not anything had changed: matched titles that have never matched, asked again
  for trailers, and ran FFmpeg over every film with no picture. Three libraries, every hour, on a
  server nobody had touched. Now a scan that finds nothing new, nothing altered and nothing missing
  ends there and says "no changes".
- **A film that will not give up a frame is no longer asked every hour.** Some never will: a codec
  this FFmpeg cannot open, a file that is really a stub, a rip that opens on black. There was no
  record of having tried, so the same ones came round again on every scan for ever — which is what
  the progress bar reading "artwork, 13 of 22" was, hour after hour, the same 22 films. A failure is
  now written against the title and left for a fortnight.
- **None of this touches a scan you asked for.** Scan, or Scan with refresh, still does everything,
  and refresh tries the stubborn films again from scratch.
- New media never depended on the hourly scan anyway. The watcher sees a folder change within a
  minute, waits for the copy to finish, and scans that one folder. The hourly pass is the safety net
  for what a folder's modification time cannot show — and now it behaves like one. If you want it
  rarer still, Settings › Libraries › Scanning.

## 1.13.1 — The TMDB logo, which 1.13.0 asked for and could not draw

- **Their mark is on the About page now**, above the notice, at 24px against LENTA's own 64 — which
  is what their terms ask for: present, and less prominent than ours. 1.13.0 corrected the wording and
  left a space for the logo, because it is their trademark and not something to approximate.
- It lives in the source tree, where it survives. The installer and the publish script both copy
  `web/` with `rsync --delete`, so a file placed on the server or in a clone by hand is removed by the
  next install — quietly. A test now fails if it goes missing, or if something that is not an SVG
  turns up in its place.

## 1.13.0 — Keeping to TMDB's terms, and making their key a one-minute job

- **The attribution now says what TMDB require it to say.** Their terms give the sentence word for
  word; LENTA was using the shorter version everybody uses, which reads perfectly well and is wrong.
  It is corrected on the About page, in the README and in the third-party notices, and their logo now
  sits beside it — smaller than LENTA's own, as they ask.
- **Nothing of theirs is kept for more than five months.** Their terms allow their content to be
  cached for six. A poster downloaded into the cache and a title's details in the database are both
  their content, and both used to sit there for ever. Both are now re-fetched at five months, whether
  or not anything about them changed. Titles matched by an older LENTA have no record of when they
  were fetched, so they are all refreshed once, quietly, in the background.
- **A TMDB key can be set before the first start.** `LENTA_TMDB_KEY` in a compose file, on the line
  under the media folders you are already editing, and the server comes up with metadata working. It
  only ever fills an empty setting: a key entered in Settings is yours and is never overwritten.
- **And when there is no key, the page that says so is useful.** A link straight to the page that
  makes one, how long it takes, and the plain fact that everything else works without it — your
  files scan, play and remember where you got to.
- **LENTA will not ship a key of its own, and now says why where somebody would be tempted to add
  one.** A TMDB key is licensed to the person who made it and may not be passed on. Other media
  servers do ship one. A test looks for an embedded key so that a future good intention cannot.

## 1.12.0 — LENTA in a container, so it can be installed by people who are not me

- **`docker compose up -d` and it runs.** Until now the only way in was a clone and a sudo script on
  Ubuntu 24.04 or 26.04, x86-64. That is a wall for most of the people who would otherwise try this:
  they run a Synology, an Unraid box, a Proxmox container, a mini PC with whatever is on it. There is
  now an image, a compose file with two media lines to edit, and nothing else to decide.
- **The same promise about drivers, kept in the container too.** No NVIDIA, Mesa or VA-API package is
  installed anywhere in the image. FFmpeg is the same self-contained build the bare-metal installer
  uses, and the card comes from the host — `--gpus all` for NVIDIA, a passed-in `/dev/dri` for Intel
  and AMD. A test greps the Dockerfile for driver packages, because a promise made in two places is a
  promise that can be broken in one of them.
- **A tuner works in a container.** Pass in `/dev/dvb` and the group that owns it and Live TV scans,
  locks and builds its guide exactly as it does on a host. `tv-check.py` runs inside the container too,
  for the frequency that finds a carrier and will not lock.
- **It does not run as root.** The container starts as root for one job — giving the data folder to
  the account that owns your media, which on a NAS is rarely uid 1000 — and then becomes that account.
  The server itself refuses to be root, here as everywhere else. Start the container as a user instead
  and that step is skipped entirely.
- **The signing key cannot reach a published image.** `android/` is out of the build context, `*.pem`
  with it, and the workflow greps the image it just built for the key before publishing anything.
- **The image builds itself.** Every push builds it, every version tag publishes it to ghcr.io, and
  every build starts the thing and waits for the server to answer for itself before any of it counts.

## 1.11.2 — The mini player survives a closed tab too, without two tabs fighting over it

- **Close the tab, open LENTA again, and the film is still in the bar.** 1.11.1 only survived a refresh:
  where it was kept belonged to the tab and died with it. It now outlives the tab — same title, same
  place, still paused, one press of play away.
- **Opening a second tab does not steal the film from the first.** The place is now somewhere every tab
  can see, so a tab that finds a film there asks the others out loud whether one of them is showing it,
  and any tab that is answers within a moment. An answer means leave it alone; silence means nobody has
  it and this tab may pick it up. Asking beats guessing from a timestamp: a closed tab stops answering
  at once, so closing one and opening another carries the film straight across with no waiting, while
  two tabs open side by side never end up playing the same film at each other.
- **It is nobody else's business what you were watching.** The place now names the account it belongs
  to, and is not handed to a different one signing in on the same browser.
- **A day old is too old.** Past that it is not where you left off, it is last week, and Continue
  watching is the right place to pick that up from.

## 1.11.1 — Refreshing the page no longer throws the film away

- **The mini player survives a refresh.** With something playing in the bar at the bottom, pressing F5
  used to lose it: the bar went with the page, and getting back meant finding the title again and
  pressing Resume. A browser keeps nothing of a video across a page load, so LENTA now writes down the
  little it takes to build one again — which title, which file, and the position at the moment the page
  went away — and puts the bar back where it was.
- **It comes back paused, with the picture already there.** A page that starts making noise by itself
  is not what anyone pressing refresh asked for. One press of play carries on from the same place.
- **It belongs to the tab it was playing in.** The place is kept in the tab's own store, so a second
  tab does not sprout a player of its own, and closing the tab forgets it rather than producing last
  night's episode a week later. Closing the mini player, or opening it back out to full screen, forgets
  it too — refreshing the full-screen player opens the full-screen player, as it always did.
- Live TV is deliberately not kept: a broadcast has no position to come back to, and the tuner was
  handed back when the page went away.

## 1.11.0 — Settings can now say what this actually is

- **There is an About page.** Until now LENTA never told you its own version anywhere you could get at
  it without being an administrator — the number was on the admin dashboard and nowhere else, which is
  the one place you cannot reach from a television while something is going wrong on it. Settings ›
  About now says the version, the licence, how long the server has been up, what the library holds and
  how large it is, what the machine is, whether transcoding is on the graphics card or the processor,
  and what everything is built on: Python, FastAPI, SQLite, FFmpeg, with their versions.
- **It also says which of the two clients the device in front of you was given.** A 2017 television and
  a 2024 one run different builds of the same app, and almost every television fault starts with not
  knowing which one is on the screen. The page names it — "Standard build" or "Compatibility build —
  for televisions from 2017 to 2022" — along with the screen size, whether it is in television mode,
  and, on an older engine, which of CSS variables, grid, sticky position and flex gap it has to do
  without. One photograph of that page now answers the first three questions of any TV problem.
- **Everyone can read it, and nobody reads more than they should.** The counts are the libraries that
  account is allowed to open, so a restricted account cannot use the page to measure the rest of the
  server. Paths, free space, the service account, the listening address and the number of accounts are
  shown to administrators only, and no key, token or password is anywhere in what the page asks for.
- **The credits are on it, where they belong.** The Movie Database, JustWatch for what is on which
  streaming service, KinoCheck and YouTube for trailers, OpenSubtitles, Wikipedia and OMDb, and the
  broadcast's own tables for the Live TV guide — with the attribution TMDB asks for and the one
  JustWatch requires. And the licence in plain words: public domain, nothing to ask anyone for.
- It is read-only. There is no Save button on it, because there is nothing on it to save.

## 1.10.13 — The ring, the logo, the controls, and the two columns of Settings

- **The focus ring is white on a television, in every theme and on every set.** It used to be painted
  in the theme's accent — and an accent is a custom property, so the sets that have never heard of one
  were served the plain fallback the stylesheet was built with, which is the default theme's amber.
  A 2017 Samsung drew a yellow ring over a Netflix-red page. White also simply does the job better:
  an accent is chosen to look right as a word or a badge, not as the one mark on the screen telling
  you where you are, over artwork of every possible colour. A dark halo keeps it visible on pale
  pictures, and a line that is filled white needs no edge at all.
- **The name is level with the menu again.** The menu down the side keeps fourteen pixels under the
  name to clear the first link. In a bar those fourteen pixels are inside the thing being centred, so
  the name rode seven pixels high — and the old remedy, a margin on the picture, only halved it.
- **The player's controls let go in the end.** A mouse keeps them up by resting on them and takes
  itself away; a remote has nothing to rest and nothing to take away, so since 1.10.9 they stayed on
  the picture for the whole film. They now get a longer run while the ring is on them and are then let
  go, with the ring taken off them. ▲ or ▼ brings both back at once.
- **Settings behaves like two columns, because it is two columns.** The list of settings pages down
  the left now works like the menu: ▲ ▼ walk it, ▶ leaves it for the panels, ◀ comes back to it. What
  made it feel strange was a ▼ halfway down a panel slipping sideways into that list, simply because
  the next thing below happened to be four pixels nearer over there.

## 1.10.12 — A great deal less work for every press of the remote

- **One press of an arrow now asks the engine about seventeen things instead of four hundred.** Working
  out where the ring goes next means comparing where it is against where everything else is, and asking
  the engine where something is forces it to lay the whole page out before it can answer. That was the
  single biggest cost of the remote, and most of it was wasted: ◀ ▶ along a row of pictures can only
  ever end on another picture in that row, ▲ ▼ can only end in a row near this one, and the menu is
  only in the reckoning when the press is trying to reach it. So each press now measures the block the
  ring is standing in and its neighbours, and the menu only when it might be the answer.
- **Holding the key down costs far less than it did.** A remote sends about twenty presses a second,
  and each one used to be a full round of questions and its own scroll. Nothing about the page changes
  while the ring crosses it, so a burst is now worked through on one frame from one set of
  measurements, and the page is scrolled once at the end. Eight presses with no pause: 61 questions and
  one scroll, where before it was a thousand questions and eight scrolls.
- **One scroll per press instead of two.** Bringing the ring into view asked for the nearest position,
  measured where that had put it, and then often scrolled again to centre it — two layouts and two
  repaints for one press. The same question is answered before scrolling at all.
- **The banner is now a row like any other**: ◀ ▶ walk its own buttons and stop at the end of them,
  rather than leaping into the pictures below.
- The tests measure all of this rather than describing it: at most a fifth of the page measured for one
  press, a burst costing less per press than a single press does, and the page scrolled once for eight.

## 1.10.11 — Playback settings, built for a room rather than a desk

- **The player's settings panel is now a television's panel.** It was the laptop's: a two-column grid
  in the lower middle of the screen, thirteen-pixel labels, a column of values a thumb wide, and
  two-thirds of a 1920-wide screen left empty either side of it. Nothing about it said which line the
  remote was on. On a 2017 set it was worse — those engines have no CSS grid, so the label and value
  pairs ran out in a single row and the whole panel disappeared off the side of the screen.
- It is now a tall panel down one side, one setting to a line with its value beside it, in type meant
  to be read from a sofa. The line the ring is on is filled in white rather than outlined, because an
  outline is a hairline from three metres. The film keeps playing beside it.
- **The list that opens when you press OK is the same size now** — and so is the one behind a library
  page's genre and sort boxes, which is the same list.
- Laid out with a wrapping flex row rather than a grid, so the oldest sets lay it out the same way the
  newest do. Measured in the tests: every setting level with its own value, every value beside its
  label rather than under it, the whole panel on the screen, and nothing smaller than twenty pixels.

## 1.10.10 — The panels inside the player took no notice of the remote

- **Fixed: the playback settings panel could not be used with a remote.** It is drawn inside the
  player, and the remote decides what the arrows mean by asking what is on top — which was still the
  player. So the ring stayed on the controls behind the panel, the arrows went on meaning "seek the
  film", and the panel sat there taking nothing, however many times you pressed.
- The panel is now a layer in its own right: the first arrow puts the ring inside it, the arrows walk
  its rows, OK offers the choices for a row, and Back peels one layer at a time — the choices, then the
  panel, then the player. The subtitle, audio, quality and play-queue panels all come the same way.
- The transport keys (play, pause, forward, back, stop) still mean the same thing whatever is drawn
  over the picture.

## 1.10.9 — The remote could not reach the player's controls

- **Fixed: inside a film, nothing on the remote worked but ◀ ▶.** Pressing ▲ or ▼ over the picture is
  meant to bring the controls up and put the ring on one of them. It looked for the play button by an
  id that had been renamed, found nothing, and left the ring where it was — so the player went on
  believing the ring was not on its controls, and every arrow afterwards fell through to seeking. Ten
  seconds forward, ten seconds back, and nothing else on the remote did anything at all.
- It now takes whichever control is actually there, and tries again on the next frame if the controls
  were still being drawn.
- **And they no longer fade out from under the ring.** A mouse keeps the controls up by resting on
  them; a remote has nothing to rest. Three seconds later they would vanish with the ring still on a
  button, and the arrows quietly went back to meaning something else with nothing on screen to say so.

## 1.10.8 — The ring could go in but not come out

- **Fixed: on a library page the remote could not get back to the menu.** The first thing above the
  pictures is the genre box, and a drop-down was being left to the engine: every arrow belonged to it
  from the moment the ring arrived. Nothing on screen moved, however many times ▲ was pressed, and the
  menu — New Movies, All Movies, Settings, all of it — was unreachable without leaving the page.
- **Drop-downs are now opened with OK**, which offers their choices as LENTA's own menu, with a tick
  against the one in use. The arrows go back to meaning "move the ring", on a drop-down as everywhere
  else. This also makes them work at all on a set whose browser has no drop-down of its own to show.
- **Coming back to the top menu brings the page with it.** The bar lies across the top of the page, so
  arriving there with the page still scrolled left the banner cut through the middle with the menu over
  it. That was the mess at the top of the screen when you walked back up Home.
- **Fixed: the Top 10 row was a pile-up on a 2017 set.** Every measurement in that row — the width of
  the tile, the width of the big hollow numeral, how much of it the poster covers — is arithmetic over
  custom properties each card sets on itself, and Chromium 47 has never heard of them. The numeral came
  out at whatever size it liked and the poster landed on top of it. Those sets now get plain posters:
  the row still says what is best rated, it just does not count them out in six-foot numerals.

## 1.10.7 — Back out of a film, and a lighter page to move around

- **Fixed: Back did nothing while a film was playing.** The player has no Back button of its own — Stop
  lives in the … menu, which is no way out with a remote in your hand — and the remote was clicking for
  a button that is only ever drawn on the error screen. It found nothing, did nothing, and reported
  success. On a television that is the whole app stuck on one film. The player is now asked directly,
  and answers: a settings panel on top of it closes first, the player itself after.
- **Moving the focus about costs a third of what it did.** One press of an arrow asked the engine where
  every focusable thing on the page was — four hundred of them on Home, and the engine must work out
  the whole layout before it can answer the first. Rows are now measured one question each, and a row
  nowhere near the screen takes all of its cards out of the reckoning with it. One press: 400 position
  questions down to about 120, and 110 style questions down to 60.
- **The key watcher now reports playback too.** Which of the four routes a film took to the screen —
  the file itself, hls.js, or the set playing the playlist on its own — what it was asked to start at,
  and whether anything ever arrived, with the picture's own error if it did not. A television has no
  console to open and no address bar to type in, so "it doesn't play" was as far as anyone could get.

## 1.10.6 — One press of Back is one Back

- **Fixed: a single press of Back was acted on three times.** The key watcher on a real Samsung set
  showed every press arriving as two Tizen hardware events and one ordinary key press — in that order,
  on both the 2017 and the 2024 television. LENTA answered all three, so one press walked back three
  pages at once. From anywhere shallow that is straight out of the app, which is exactly what "the Back
  key does nothing" looks like from the sofa.
- The two hardware events are the *same* event seen twice, once on its way past the document and once
  at the window, so that pair is now recognised by marking the event itself rather than by guessing at
  a stopwatch. The key press that follows is a third report of the same thump of the thumb, and is
  folded in with it. Two presses a moment apart still count as two.
- **The key watcher now says what LENTA did**, not only what the remote sent: closed the menu, left the
  player, went back a page, left the app — or that there was nothing left to close. A dead key is
  otherwise unanswerable from anywhere but the room the television is in.
- Leaving the app now reports which way out worked. A set that has navigated to the server may no
  longer hold the Tizen object that closes the app, and silence was indistinguishable from a bug.

## 1.10.5 — The 2017 television's client could not draw Settings

- **Fixed: on a Samsung set from 2017–2022, Settings died with "This page didn't load".** The client
  built for those engines was being asked for `append` — the method that puts anything on the page —
  and Chromium 47 has no such method: it arrived in Chromium 54. The build fills in what those engines
  lack, and this was simply missing from the list.
- The same gap took My list, and every dialog, drop-down menu and message in the app. They are all
  placed on the page the same way, so one absent method silenced the lot: a button on the remote would
  be pressed and nothing at all would happen.
- `prepend`, `before`, `after`, `replaceWith` and a working `replaceChildren` were missing with it, and
  are now filled in too — the old `replaceChildren` stand-in was itself written in terms of `append`,
  so it could never have run on the engine it was written for.
- **Also: the focus ring no longer yanks the page about on those sets.** Asking to be scrolled into
  view "nearest" needs a settings object that Chromium 47 cannot read; it took the object as a plain
  yes and threw the focused card to the edge of the screen on every single press. The row arrows,
  which scroll a row by script, threw outright. Both are filled in now.
- **A new test runs the old-TV client in a browser with the old TV's DOM taken away from it.**
  `tests/test_legacy_build.py` only ever asked whether the bundle *parses* on a 2017 set — and
  `el.append(child)` parses perfectly well before throwing. The new file deletes every method those
  engines lack, loads the real bundle into the hole, and walks Home, Settings, My list, the guide, a
  library and a title's page. It reports 24 failures against yesterday's build.

## 1.10.4 — Settings was unreachable from the remote

- **Fixed: in the Netflix and HBO Max themes, a remote could not get to Settings at all.** Those two put
  the menu as a bar across the top; the rest run it down the side. The navigation assumed the column
  everywhere, so in the menu ▶ meant "leave the menu" — and on a bar that is the direction you walk
  along it. The first ▶ jumped straight back into the page, and the gear at the end of the bar could
  never be reached.
- The menu is now entered and walked whichever way it actually lies: ▲ into a top bar and ◀ ▶ along it,
  ◀ into a side column and ▲ ▼ along it.
- The test suite now walks to Settings with nothing but the four arrows, in a theme of each kind. It
  fails on the old code, which is the point: everything else about the remote worked, which is exactly
  why this went unnoticed for so long.

## 1.10.3 — The key watcher, switched on from anywhere

- **Settings › LENTA app › Show what the remote sends** is now a saved preference rather than something
  one browser remembers, and it is offered everywhere rather than only on a television. Tick it on a
  laptop and the panel appears on the TV next time LENTA opens there — which is the point: the set
  whose remote is misbehaving is the worst place to go hunting for the switch.
- No panel of key codes appears on the laptop itself, where nobody asked the question.
- `?keys=1` on the address still works and now outranks the preference, instead of being quietly
  switched off a moment later when the session read the saved value.

## 1.10.2 — Reaching the key watcher from a television

- **Settings › LENTA app › Show what the remote sends.** 1.10.1 put the key watcher behind `?keys=1`,
  which is no use on a television: the app has no address bar, and the set's own browser would answer
  about itself rather than about the app, where the key is not working. It is now a switch you can
  reach with the very remote you are trying to diagnose. It shows only on a TV, turns on and off at
  once, stays on while you move about, and lasts until the app is closed.

## 1.10.1 — The banner on a television

- **Fixed: the Home banner was an empty panel on a TV.** The stylesheet hides the banner's artwork the
  moment its trailer starts. A YouTube embed on a television often never starts — so the picture was
  gone and nothing replaced it. A television now shows the banner as a picture and leaves it there.
- **That trailer was also the most expensive thing on the page.** A second video decoding behind
  everything you browse, on a machine working hard to decode one. Gone on a TV, along with the colour
  wash that re-downloaded the artwork to read it off a canvas, and the rotation that redrew the whole
  of Home every sixty seconds — which on a TV also threw away wherever the remote had got to. A trailer
  you actually ask for, with the Trailer button, still plays.
- **Back is recognised more widely.** The sets disagree about its number: 10009 on Samsung, 461 on LG,
  8 from a keyboard, 166 and 27 elsewhere, and some Tizen firmware sends an event of its own
  (`tizenhwkey`) instead of a key press at all. All of them now mean Back.
- **New: open LENTA with `?keys=1` on the TV** and every press appears in the corner — the number the
  set sent, the name it gave it, and what LENTA made of it. If Back still does nothing, that is what
  says why, in about thirty seconds.

## 1.10.0 — Genres, and the service's mark on its rows

- **Pick the genres you actually watch.** Fifteen of them in *Settings › Streaming services* — Action,
  Horror, Science Fiction, Fantasy and the rest — and the rows are narrowed to any of those rather than
  whatever is most popular overall. Leave them all unticked and nothing is narrowed.
- **The numbers come from TMDB, not from memory.** Films and series are filed under different numbers
  there, and a number remembered wrongly filters the wrong thing without ever saying so. LENTA fetches
  both lists and keeps them for a month.
- **The two are not the same shape, and the page says so.** TMDB has one *Sci-Fi & Fantasy* for series
  where films have two separate genres, one *Action & Adventure* likewise, and no Horror, Romance or
  Thriller for series at all. Those three are marked *films only*: picking one narrows your films and
  leaves your series as they were, rather than emptying the row.
- **The service's own mark sits beside each row's name**, so a row reads as "Netflix: popular" at a
  glance instead of having to be read.

## 1.9.7 — Choosing a picture actually saves it

- **Fixed: on a server that had been running since 1.9.1, picking a picture did nothing.** That version
  made the table with one picture per title and `ref NOT NULL`; 1.9.5 made it two and began inserting
  the row before filling a column, naming neither picture. On a new database both have defaults and all
  was well. On an upgraded one the insert broke the constraint — and because it was `INSERT OR IGNORE`
  the breakage was swallowed, the update then found no row, and the server answered "ok" to a request
  that had changed nothing. Every column is now named, and a save that changes no row is reported as a
  failure rather than a success.
- **The dialog closes the moment you pick a picture**, instead of waiting for the server to answer. What
  it says afterwards is still the truth: "Picture changed", or the reason it could not be.
- **New test file for upgrading a server that is already running.** Every other test starts from an
  empty folder and so gets the current schema — the one shape no real server has. This one builds the
  old tables by hand and works them, which is the only way that bug was ever going to be seen.

## 1.9.6 — The picture chooser, laid out properly

- **Fixed: the chooser was a mess.** It reused the metadata editor's styles, which describe a different
  shape — a rail of tabs beside a panel — so its two-column grid took each block of this dialog and put
  it in a cell: tabs top left, pictures top right, the link box under the tabs, the buttons adrift in
  the middle, and every thumbnail squeezed into a strip. The markup was fine; it was being laid out by
  someone else's plan. It has its own styles now: tabs, then the pictures, then the fields and buttons.
- The thumbnails keep their shape before they load, so the grid no longer jumps about as they arrive.
- The test suite now measures where the pieces of that dialog actually land — that everything was
  present and every assertion passed is exactly how the first version got through.

## 1.9.5 — Pick the picture, don't paste a link

- **The pencil on a streaming tile now shows what TMDB has.** Every poster and backdrop it holds for
  that title, best first, as thumbnails you click. Pasting a link or choosing a file is still there,
  underneath, for when none of them is right — but it is no longer the only way.
- **Wide and upright are chosen separately.** A row can be drawn either way, and a wide picture put in a
  poster's place is cropped to a strip. The dialog opens on whichever shape your rows are actually
  using, and setting one leaves the other alone.
- When TMDB cannot be asked at all, the dialog says so and why, instead of claiming the title has no
  artwork.

## 1.9.4 — Streaming tiles take the shape of the tiles around them

- **The rows now follow your artwork setting.** With wide artwork chosen, a streaming row is wide
  pictures like the rest of Home, rather than a row of portraits between two rows of landscapes. The
  services present their own catalogues this way too, so the wide picture is also the truer one.
- The wide picture is fetched and kept alongside the poster, and a title with no wide artwork falls back
  to its poster behind glass — the same thing a title of your own does in that row.
- A picture you chose yourself stands in for both shapes, since you chose it for that tile whatever
  shape the tile happens to be.
- **Fixed, found while testing:** the card named its local service mark `badge`, which is also the name
  of a function the module uses for every other card. The local name hid the function for the whole
  card, and Home failed to draw with "Cannot access 'badge' before initialization". Renamed.

## 1.9.3 — A click opens the film, not a search for it

- **Netflix titles now open on their own address.** Netflix addresses a film by a number —
  `netflix.com/watch/81757047` — so one click starts it rather than landing you on a search for its
  name. A series opens on its own page instead, because `/watch` on a series starts whichever episode
  Netflix picks rather than the one you wanted.
- **Where the number comes from**, since neither Netflix nor TMDB publishes it: Wikidata does, as
  property P1874, filled in by people for the titles they care about. TMDB already knows each title's
  Wikidata number, so LENTA asks TMDB for that and Wikidata for the Netflix one. The whole row is looked
  up in a single Wikidata call, not one per title.
- **It is asked once.** A number found is kept for good — Netflix does not renumber its catalogue — and a
  title looked up and not found is remembered too, so the same fruitless question is not asked every
  night. That one is tried again after a month, in case somebody has added it since.
- Coverage is partial and always will be: P1874 is volunteer work, thorough for well-known films and
  thin elsewhere. A title without a number opens the service's search for its exact name, as before. The
  search link is a floor, not a fallback nobody reaches.

## 1.9.2 — Streaming tiles: the pencil, the link, and the small print

- **Fixed: no pencil on a streaming tile.** On a desktop with a mouse LENTA hides a card's tools
  entirely, because a title you own shows its actions in the hover preview instead. A streaming tile has
  no preview — there is nothing of it here to preview — so the tools were its only way in, and they were
  being hidden. They now show on these tiles, bottom right, clear of the service's mark.
- **A title now opens the service itself.** It was going to TMDB's "where to watch" page: a detour
  through a third site to reach the one you already pay for. It now opens Netflix (or Max, Disney+,
  SkyShowtime, Nova Play and the rest) searched for that exact title. The services do not publish the
  ids used in their own addresses and TMDB does not carry them, so a search for the exact title is as
  close to the title's own page as can honestly be reached.
- This also removed a TMDB call per title per day, so a refresh is quicker and costs less quota.
- **The JustWatch line is off the rows.** The credit is required and is kept — on *Settings › Streaming
  services*, where somebody looking for it would go, and in `THIRD-PARTY-NOTICES.md` — but no longer as
  a line of small print above your pictures.

## 1.9.1 — The streaming tiles, finished properly

- **The tiles are your tiles now.** In the Netflix look on a phone, LENTA draws its cards through a
  renderer of its own, and the streaming tiles were skipping it — so they came out a different size
  with different corners from everything beside them. They now go through the same path and measure
  exactly the same.
- **The picture can be changed.** A pencil in the corner of a streaming tile, the same one a title you
  own has, takes a link or a file. Your choice is kept in a table of its own so it survives the nightly
  refresh that throws every fetched title away and gets them again.
- **Languages you would rather not be offered can be left out.** A service's catalogue in any country
  carries a great deal that simply is not what you watch. *Settings › Streaming services* now lists the
  languages that actually turned up in your rows, with how many of each, and you tick the ones to drop.
  Nothing is decided for you and nothing is hardcoded — the list is built from what you were shown.
- With a language filter on, a second page is fetched from each service so the rows still fill up
  rather than quietly going short. Not when the first page came back short, since there is no more to
  have and the call would be spent learning that.

## 1.9.0 — What the services you pay for are showing

- **A row on Home for each streaming service you subscribe to.** Tick them in *Settings › Streaming
  services* and Home gains *Popular on Netflix*, *Popular series on Max* and so on — what that service
  is carrying in your country, not globally. Clicking a title opens the service in a new tab. Nothing
  plays in LENTA, nothing is downloaded, and nothing of theirs is kept beyond a title, a picture and a
  link.
- **No new key and no new account**: it works through the TMDB key you already have, and the country
  comes from the one already set in *Settings › Metadata*.
- **The services offered are the ones available where you are**, in the order JustWatch ranks them
  locally — so Bulgaria is offered Nova Play and the United States is offered Hulu, with nothing about
  either written into LENTA.
- **Anything already on your server is left out**, matched by TMDB number. Being sent to Netflix for a
  film on your own disk is the one thing a media server should never do. It can be switched off.
- **The rows are named *Popular on …*, not *Top 10*.** TMDB cannot see a service's own chart, so LENTA
  does not print a rank it would be inventing. What it can see is popularity across its own catalogue,
  narrowed to that service and that country, and that is what the rows are.
- Home never waits on any of it: a row is drawn from the database, and a background refresh fetches
  twice a day. If TMDB is unreachable the rows show what they showed yesterday.
- The rows are ordinary Home sections, so they rename, reorder and hide in *Settings › Home screen*.
  They are left off televisions, where there is no second tab to open them in.
- The availability data is JustWatch's, supplied through TMDB on the condition that they are credited.
  That credit sits beside each row and on the settings page; it is why the data can be shown at all.

## 1.8.17 — The TV app stops fighting the television

- **Live TV would not start on the TV, and the whole app was slow.** One cause for both: the player
  preferred hls.js everywhere, so the television was reading each segment of the broadcast and rewriting
  it in JavaScript, continuously, on a processor built for a fraction of that work. A TV decodes HLS in
  hardware. It now plays the stream itself, with hls.js kept as a fallback — if no picture appears within
  twelve seconds, or the set reports an error, the library takes over and that set is not asked again.
  This is also why films played and channels did not: a film can be sent as a plain file, a channel cannot.
- **The remote control felt dead because the set had no time to answer it.** The backdrop on a detail page
  was a full-screen image running a 48-second animation with a blur over it, so the TV re-blurred a
  1920×1080 surface every frame, for ever; there were twenty-six frosted-glass panels besides. On a TV all
  of that is now flat colour (`web/css/tv.css`), nothing moves unless you asked it to, and while something
  is playing the page behind the player is not drawn at all.
- **Fixed: in the Netflix theme on a TV, the menu never showed which item was selected.** The rule meant
  for it was written `html.tvhtml`, which matches nothing at all. On a television the focus ring is the
  cursor, so this looked exactly like a broken remote. A bad selector throws nothing and warns nobody, so
  the test suite now fails on any misspelt `html.tv` rule.
- **Each press of an arrow key asked the engine where every card on the page was, three times over.**
  Nothing moves during a single press, so the answers cannot change: they are now worked out once.
  Measured on an eighty-five card page, 840 layout questions became 400 — one per element.
- **Half a megabyte of hls.js is no longer loaded before the app can draw anything** on a television, since
  it is usually not needed there. It is fetched only if native playback turns out not to work.
- No need to reinstall the app on the TV: it loads the page from the server, so updating the server and
  reopening the app is enough.

## 1.8.16 — Signing with a Samsung certificate, properly this time

- **Fixed: "Invaild password" with a password that was perfectly correct.** Samsung's tools hand the
  certificate password to the desktop keyring — gnome-keyring or KWallet — and a container has neither.
  So adding the signing profile reported success while storing something it could never read back, and
  signing then failed against a password that opens the files by hand. LENTA now writes the signing
  profile itself, with the password in it, which is what Tizen Studio does with secure storage switched
  off. Nothing about the certificate or the password needed changing.
- **The password is checked before any of that**, against the certificate files themselves, so a genuinely
  wrong one is one line of plain English rather than a Java stack trace several minutes later.

## 1.8.15 — Signing with a Samsung certificate works

- **Fixed: the app would not sign with a Samsung certificate.** Adding the certificate as a signing profile
  succeeded, but the packager never used it: Samsung's CLI keeps a separate setting for where profiles
  live, and mentions it only as an aside when adding one. The installer now sets it, which is the whole
  difference between "An error has occurred" and a signed app.
- **The packaging step prints its reason too**, from the same log inside the container that was being
  discarded. Both halves of the signing now say what went wrong rather than pointing at a vanished file.

## 1.8.14 — The TV installer stops hiding the certificate error

- **Fixed: "An error has occurred. See the log file" — and the log was unreachable.** Samsung's tools write
  their reason into a log inside the container the installer runs them in, which is thrown away the moment
  it exits. That log is now printed when making the signing profile fails, along with a plain explanation
  that the usual cause is the certificate password.

## 1.8.13 — The TV installer says what went wrong

- **Fixed: a failed install on the TV reported only an exit code.** Samsung's own message was captured into
  a variable and printed afterwards — but a failure ended the script at the assignment, before anything
  could be printed. The reason the TV gave is the entire point, and it was the one thing thrown away.
  It is now always shown, and a refused install points at the Samsung certificate instructions.
- The Samsung TV guide has the corrected path to Developer Mode on recent firmware: **App Settings is the
  last item at the bottom of the Apps page**, not a gear at the top. It also now covers sets where
  Developer Mode is gone entirely — the TV's own browser needs none of it.

## 1.8.12 — Samsung TVs, 2017 to today

- **Fixed: 42 layout fallbacks for older TVs matched nothing at all.** The build works out which boxes
  need a stand-in for `aspect-ratio` and for `gap` — neither of which a TV engine before 2023 knows — but
  any rule written under a comment had that comment caught up in its selector, which made the fallback
  invalid. It was swallowed silently, so the boxes simply had no size on the TV. Channel tiles and much
  else were affected.
- **Fixed: the old-TV client was a day out of date**, which on a Samsung from 2017 to 2022 meant no
  channel logos, no channel rows on Home, no programme guide — none of it, with nothing to show anything
  was wrong. A new check refuses to let the client be older than the app it is built from.
- **Channel ▲ and ▼ on the remote change channel** while you are watching live TV, rounding from the last
  channel back to the first. The channel you came from is kept warm, so going back up is instant.
- The old-TV client is checked for syntax no engine of that age can read, and for the fallbacks it needs.

## 1.8.11 — Channels stay ready when you leave them

- **Going back to a channel is now instant.** A channel you leave is no longer torn down after twenty
  seconds: the tuner stays locked and the converter keeps writing for **30 minutes**, so returning joins
  what is already running instead of tuning and waiting all over again.
- **Starting another channel does not disturb the first.** Each kept channel holds its own tuner input,
  so they sit side by side for as long as there are inputs to hold.
- **Up to five are kept, stalest out.** When there are more than five, or when a channel you want now
  needs an input, the one left longest ago gives way — never one somebody is watching, and never a more
  recent one. A channel being watched is never interrupted for any of this.
- **A kept channel that has stopped producing is let go** rather than holding an input you would find
  dead on return.
- Settings › Live TV marks which channels are being kept ready and for how long they have been idle.

## 1.8.10 — No name under a picture that already carries it

- **The HBO Max theme no longer repeats the title under the tile.** It was the only theme without that
  rule: a card showing the title's own artwork had its name written underneath as well, which made a
  shelf of films read like a list. A text-free picture now gets the name written across it instead, as
  the Netflix theme already did.
- **Live TV keeps its captions**, in every theme — a station logo names the channel, not what is on it,
  so the programme underneath is the only thing saying what you would be watching.

## 1.8.9 — Making sure the guide cannot spoil a channel

- **Fixed a race that could have taken a tuner out from under a picture.** The sweep chose a spare input
  and then said it had taken it, and between those two steps a channel starting at that moment could be
  handed the same input — after which the sweep would retune the frontend and the channel would stop.
  Choosing and claiming now happen together, under the same lock a channel start uses.
- **Fixed: a guide filter could outlive the channel it rode in on.** It was only asked to stand down when
  a table arrived, so on a quiet multiplex it could sit open for up to three minutes after the channel
  ended — on a frontend that may since have been retuned. It is now asked between every read.
- **Collecting the guide can be switched off, each way separately** (Settings › Live TV): while watching,
  and tuning spare inputs. They carry different risks, so they can be ruled out one at a time.
- **The stream's own log now says when the guide is being read**, so if a channel does misbehave it is
  plain whether collecting was going on at the time rather than a matter of opinion.

## 1.8.8 — A guide page, and the rest of the channels

- **A proper guide.** Live TV › *What's on*: channels down the side, time across the top, Earlier / Now /
  Later to move about, and a line showing where you are. Programmes are drawn at their real length, so a
  two-hour film is twice the width of an hour of news rather than everything being the same box. Click
  one for its description, or the channel to start watching it.
- **The multiplexes nobody watches now fill themselves in.** Watching only ever collects the guide for
  the multiplex you are on — about nine of your channels. LENTA now also tunes the others whenever a
  tuner input is spare, taking the one whose guide is stalest first.
- **A viewer always outranks the sweep.** It holds an input only while nothing else wants one, declares
  which input it has so nothing hands it out twice, and gives it up within a fraction of a second when
  somebody asks for a channel — before any channel that is merely being kept warm is disturbed.

## 1.8.7 — The programme guide

- **LENTA now knows what is on.** The guide is not fetched from a website and needs no subscription or
  XMLTV file: a DVB multiplex carries its own, describing every service on it. Watch any channel for a
  minute or two and the guide for every channel on that multiplex fills itself in. A few evenings of
  ordinary viewing and the whole line-up has one.
- **Collecting costs nothing you would notice.** It is a filter of its own on the tuner carrying a few
  tens of kbit/s of text, while the picture arrives through the stream the converter reads. If it fails
  it says so in the log and the channel plays on regardless.
- **What is on appears under every channel** — on the Live TV page and under the channel tiles on Home,
  with a line showing how far through the programme you are, and the start and end times in your own
  clock rather than the broadcast's UTC.
- **The guide survives a rescan.** Programmes are filed against the channel's identity in the network,
  not its row in the database, so rebuilding the channel list does not throw the guide away.
- Settings › Live TV reports how many programmes are held, for how many channels, and how far ahead.

## 1.8.6 — Two bits of tidying

- **Fixed: a line under the menu in the HBO Max theme.** The bar carries a border that is invisible until
  you scroll, when it becomes the divider under the black bar — but the fade behind the bar was being
  painted underneath that border and left a dark seam along it. The fade now stops short of the border.
  The divider still appears when you scroll, as it was meant to.
- **Channel tiles on Home no longer show the channel number.** The Live TV page still numbers its
  channels, because that grid is your provider's line-up; a row you picked by hand is not, and numbers
  out of sequence there only looked like gaps. Every theme.

## 1.8.5 — Channel logos sit properly in every theme

- **Fixed: a tall station logo stretched its tile.** In the Netflix theme a channel tile grew to fit a
  tall logo — Viasat History, for one — leaving one card taller than its neighbours and its name out of
  line with the rest of the row.
- **Logos now keep their own shape.** They were being given a fixed box to fill, which squashed a wide
  wordmark and cropped a tall crest. Each logo is bounded on both sides instead and sits at its own
  proportions, a little larger than before, so a row of them reads evenly whatever shape they are.
- The Live TV page and the Home rows now size artwork identically, so a channel looks the same in both.

## 1.8.4 — Channels start faster

- **A channel appears in about half the time.** Nothing can play until a few whole segments exist, and
  segments were two seconds each — so three of them cost six seconds before the first picture, whatever
  the tuner did. Segments are now a second and two is enough to start.
- **Every diagnostic line is now timed.** *Show what the stream is doing* puts a stopwatch against each
  step, so "slow to start" can be told apart: a tuner slow to lock, tables slow to come round, or the
  converter simply waiting for picture.
- **Fixed: flipping channels could run out of tuner inputs with nobody watching.** A channel is kept warm
  for twenty seconds after you leave, so flipping back is instant — but those warm channels still held an
  input, and flipping through more of them than the stick has inputs ended in "every tuner input is in
  use" while nothing was actually playing. A channel someone is asking for now takes the input back from
  whichever has been empty longest.

## 1.8.3 — A Home section of your own channels

- **Home sections can now be live channels.** Settings › Home screen › *New section*: tick **Live TV**
  under *Fill it from* and **Channels** appears in the *Shows* list. Choose it and a **Choose channels**
  button opens the whole line-up, each with a tick — ticked is in the section, unticked is out. Search
  the list, or use *All* and *None* on whatever the search is showing. The section shows them in your
  provider's own numbering, not the order you ticked them, and clicking one starts watching.
- **A channel that disappears takes care of itself.** Rescan and a channel that no longer exists simply
  drops out of the section rather than leaving a dead tile.
- **Fixed: a monogram could outlive the logo that replaced it.** Channel artwork was cached for an hour,
  so after finding logos the old monograms stayed put and no amount of reloading shifted them — only
  clearing the browser's cache did. Artwork is now checked on each visit and changes as soon as it changes.
- **Fixed: Escape closed every open dialog, not just the top one.** Backing out of a picker no longer
  throws away the section you were in the middle of editing.

## 1.8.2 — Find channel logos actually does something

- **Fixed: *Find logos* did nothing at all.** The dialog took your answer and threw it away, so pressing
  the button looked like pressing a dead key. It now runs.
- **Logos arrive in seconds rather than a minute.** A hundred channels meant a hundred small files fetched
  one after another; they come a few at a time now.
- **When a collection cannot be read, LENTA says why.** "It did not answer" sent you looking in the wrong
  place — the message now repeats what the other end actually said, whether that is a rate limit, a moved
  repository or a name that does not resolve.

## 1.8.1 — Channel artwork

- **Every channel has artwork now.** A broadcast carries no logo, so one is found by matching the channel's
  name against a collection of them — *Find channel logos* in Settings › Live TV. Name your country and
  press the button; a collection is set up by default, and a different one can be used instead. The
  collection is asked what it holds and the names are matched against that, rather than guessing at
  addresses, so a source organised differently matches fewer channels instead of filling the page with
  broken images.
- **Your country decides which version of a channel you get.** Plenty of names exist in a dozen countries;
  naming yours picks the local one, so Bloomberg TV is the Bulgarian one rather than the Turkish.
- **Names are matched forgivingly**: *Star Channel HD* and *Star Channel* are one channel, so are *24Kitchen*
  and *24 Kitchen*, and Cyrillic is transliterated — *СКАТ* finds a file named *skat*, *Наше Кино* finds
  *nashe kino*. Country-tagged filenames like *btv-bg.png* are allowed for. Channels that are genuinely
  different stay apart: *bTV* never matches *bTV Action*.
- **Whatever is unmatched gets a monogram** drawn from its own name — initials on a coloured tile, the same
  colours for the same channel every time, in the name's own alphabet. A wall of those looks deliberate; a
  wall of blank boxes looks broken.
- A logo you set by hand, or one a playlist supplied, is never overwritten.
- Groundwork for the programme guide: the broadcast's own event tables (EIT) are now parsed — titles,
  descriptions, times and genres, in any of the alphabets DVB uses. Nothing shows it yet.

## 1.7.4

- **Opening Settings › Live TV no longer disturbs the channel you are watching.** That page asks every tuner
  input what it is, which means opening it and sending it control commands — and on a USB stick, more so one
  passed through to a virtual machine, that traffic competes with the stream the same stick is carrying. An
  input that is delivering a channel is now reported from what is already known, and left alone.
- **A live channel carries on in the mini player when you browse away**, instead of being closed. A film can
  be resumed; a broadcast cannot, and closing it hands the tuner back. Going to Settings to read the log no
  longer ends the thing you are reading about.
- **Returning to a channel that is already playing brings it back up** rather than starting it again. The
  round trip through Settings and back was tearing the stream down and re-tuning for no reason.

## 1.7.3

- **One bad audio frame no longer takes the channel down.** Broadcast audio arrives with the occasional
  corrupt frame, and the muxer was waiting for the troubled stream — so it stopped writing segments while
  FFmpeg was still running happily, and the channel starved. The two streams are now written independently,
  and re-encoded audio is resampled so a dropped frame is filled rather than passed on.
- **A converter that is running but producing nothing is restarted.** Until now only one that had exited was
  picked up; one that was stuck — which is what a stream it cannot get past looks like — was merely noted in
  the log while the channel died. Twenty seconds without a segment and it is started again, costing a short
  gap instead of the channel.

## 1.7.2

- **Fixed "the tuner stopped responding (Invalid argument)" in 1.7.0 and 1.7.1.** Taking one programme's pids
  was done with a single filter plus DMX_ADD_PID for the rest, which the kernel rejects: extra pids are only
  allowed on a filter that delivers to the demux handle itself, not to the dvr device. It now sets one filter
  per pid, which the kernel merges onto the one dvr device, and the saving is the same.
- **And if a driver refuses per-pid filtering for any other reason, the channel still plays.** It falls back
  to the whole multiplex — wasteful, but far better than refusing to show anything — and says so in the log.

## 1.7.1

- **A channel no longer ends because the converter fell over.** The tuner is still locked and still ours; only
  FFmpeg stopped, and broadcast streams glitch — a moment of interference is enough. LENTA now starts the
  converter again, up to five times, carrying on the segment numbering where it left off so the player sees a
  short gap rather than a stream that rewound. Only after five goes does it admit the channel is broken.

## 1.7.0

- **A channel now takes only its own packets off the tuner, not the whole multiplex.** This is why a channel
  could play smoothly for a few seconds and then freeze — and why two channels on the *same* frequency, with
  identical signal, behaved differently. LENTA was carrying every channel on the multiplex (around fifty
  megabits a second on cable) down a USB link that only ever needed to deliver one (under ten). The kernel's
  buffer holds barely a second of a full multiplex, so any hiccup overran it, and an overrun is not reported —
  it quietly corrupts the stream. Taking the programme's own pids instead cuts the traffic by about 85% and
  gives the same buffer several seconds of headroom rather than one.
  It matters most where the tuner is passed through to a virtual machine, where every megabit is dearer.
- The second audio track and the subtitle streams are left behind too: bandwidth that was carried across and
  then discarded.

## 1.6.9

- The *Would not start* panel no longer promises FFmpeg's output for a channel that never reached FFmpeg.
  A channel is tuned first and converted second, so when the tuner cannot lock there is nothing for FFmpeg
  to say — the tuning attempts are the record, and the panel now says so.

## 1.6.8

- **A silent first pass is no longer taken as proof.** A frontend handed over moments earlier — by a scan
  that has just finished, or by the previous channel — can need a beat before it hears anything at all.
  Version 1.6.6 dropped the second attempt that 1.6.3 had, so a tuner that was merely still settling was
  reported as receiving nothing. It now waits two seconds and tries the whole ladder again.
- **The failure record shows the signal reading**, so "nothing arriving" can be told apart from "the tuner
  was not listening yet" without guesswork.

## 1.6.7

- **The check tool no longer calls a deliberate unplug "USB trouble".** Pulling the stick out logs a plain
  "USB disconnect", which was being reported alongside genuine faults — sending you to hunt a port problem
  you had caused yourself a minute earlier. Resets, enumeration errors and over-current are still flagged.
- When nothing at all arrives on a frequency, the advice now includes power-cycling the stick, which is what
  an em28xx that has wedged needs.

## 1.6.6

- **A combination that finds the carrier is now given time to finish locking.** 2.5 seconds is a scanning
  budget, not a locking one: a weak or dirty multiplex can take several seconds to pull in. When one of the
  attempts reaches the carrier but runs out of time — and nothing else sees the multiplex at all, so it is
  the right one almost by definition — it is retried with twelve seconds. This applies to scanning and to
  watching alike.
- **The check tool prints the signal after each attempt**, so a feed that has weakened since the scan is
  visible rather than inferred, and it now distinguishes the two failures that look identical: nothing
  arriving at all, versus a carrier that is there but too poor to decode.

## 1.6.5

- **Fixed `tv-check --freq`, which only ever tried the aerial band.** Asking it about a frequency on a cable
  feed produced "DVB-T: nothing | DVB-T2: nothing" and told you nothing at all — which is the one moment
  anybody reaches for that option. It now tries the frequency every way the tuner could carry it: both
  bands, every symbol rate, the stated modulation and automatic, printing how far the demodulator got on
  each, and reads the channel table when it locks.

## 1.6.4

- **The modulation is no longer taken on trust.** A cable network's own table states the modulation of each
  multiplex, and when it is wrong — QAM-256 where the mux is really QAM-64 — the tuner never locks, however
  right everything else is. The saved value is still tried first, then the demodulator is asked to work it
  out for itself, across every symbol rate. Six combinations instead of three.
- **A failure to lock now shows its working**: every combination tried and how far the demodulator got on
  each ("signal, carrier" means the mux is there but will not decode; "nothing" means nothing is arriving).
  The message says which of those it was and what to do about it, and the whole list is kept under
  *Settings › Live TV › Would not start*.
- A channel that fails before FFmpeg ever runs is now recorded there too — previously those left an empty log.

## 1.6.3

- **Fixed channels that scanned perfectly and then would not play.** A cable network picks its own symbol
  rate and a terrestrial frequency may be DVB-T or DVB-T2, so a scan tries each in turn — but it saved the
  parameters it *started* with rather than the ones that actually locked. Any channel found on the second or
  third attempt was therefore stored with tuning that cannot lock, and watching it failed with "the tuner
  could not lock onto 530 MHz". The scan now records what worked.
- **Channels already scanned are repaired as you watch them**, without a re-scan: the player climbs the same
  ladder of possibilities, and when it finds the one that locks it writes it back to the channel, so the
  next time is immediate.
- **An input is no longer offered before it is really free.** Stopping a stream announced the input as
  available while its frontend was still being closed, so the next channel asked the tuner to lock while the
  driver was still settling — an intermittent, baffling failure to lock on a frequency that works.

## 1.6.2

- **A channel that will not start now says why.** "The channel did not start in time" was all you got, even
  when FFmpeg had already explained itself: the stream was torn down — taking its account with it — before
  anyone could read it, and a race meant the reason often had not been collected yet either. FFmpeg's own
  words are now in the message, at once rather than after a half-minute wait.
- **Settings › Live TV keeps the last few failures**, each with what FFmpeg said, since the stream itself is
  gone by the time you go looking.
- **Re-encoding is given longer to get going** than passing a stream through, because a standard-definition
  broadcast converted in software takes a while to produce its first seconds.

## 1.6.1

- **A channel no longer starts on an empty tank.** Playback began as soon as the first segment existed, so
  the player showed a second of picture and then sat buffering while it waited for the next one. It now waits
  for a few segments and starts behind the live edge, which is how live streaming is meant to work.
- **Segments are kept a little after they leave the playlist**, so a player that asks for one a moment late
  gets it instead of a 404 that looks like the stream breaking.
- **The player recovers from a stall** by stepping back to where the stream actually is, and retries a
  dropped segment several times before giving up. Giving up now offers *Try again*.
- **Settings › Live TV has a "Playing now" panel**: what is on, which input it holds, what the channel is
  made of, whether it is being passed through or re-encoded, how many people are watching, and how many
  segments have been produced in how long. *Show what the stream is doing* prints FFmpeg's own account,
  which is what to send when a channel stutters.

## 1.6.0 — Live TV plays

- **Channels can be watched.** Click one in the Live TV library and it plays: LENTA tunes a free input,
  takes the whole multiplex off the adapter, picks that channel out of it and sends it to the player.
- **A channel already in H.264 and AAC is passed through untouched.** What the channel is made of is read
  from the stream's own programme table before anything starts, so only the channels that need it — the
  MPEG-2 and MPEG-audio ones, of which Bulgarian cable has plenty — are re-encoded, on the GPU when there
  is one.
- **Everyone watching the same channel shares one tuner.** A second channel takes the stick's other input;
  a third says which channels are already on rather than failing quietly. A tuner is handed back about
  twenty seconds after the last viewer leaves, so flipping between channels does not pay to retune.
- **A scan will not pull a channel out from under a viewer.** It uses the stick's other input if one is
  free, and refuses by name if not. Watching is refused while that stick is mid-scan, for the same reason.
- The player drops what a broadcast has no use for: no seek bar, no skipping, no next episode, no resume
  position. A **LIVE** badge sits where the clock would be, and the mini player works as it does for a film.

## 1.5.2

- **Fixed the scan missing every cable channel.** The aerial UHF channels and the European cable raster
  share exactly the same 40 frequencies, 474 to 786 MHz. The scan remembered which frequencies it had
  already tried without remembering which band it tried them on, so once the aerial pass had been through
  474–786 MHz the cable pass skipped all of them — which on a cable feed is precisely where the channels
  are. A scan on cable would sweep the two ends of the band, find only the operator's data carriers, and
  report nothing found. The check tool never had this fault, which is why the two disagreed.

## 1.5.1

- **A scan now says what it saw.** When a scan finds nothing and `tv-check` finds a full line-up, there was
  no way to tell which part disagreed. Every frequency tried, and what the demodulator reached on it, is now
  recorded and shown behind *Show what the scan saw* on the Live TV page, as well as written to the log. Every
  way a scan can give up early leaves a line too, so "gave up before tuning anything" no longer looks exactly
  like "swept the whole band and heard nothing".
- **The time of the last scan is shown**, so a result from this morning is no longer mistaken for the scan you
  just ran.
- **A tuner that reports no standards is no longer scanned with an empty plan.** It falls back to what the
  input said when it was first found, and failing that tries aerial and cable both — and if there is still
  nothing to try, it says so instead of reporting "found 0 channels".
- The scan and the check tool now share one piece of code for reading the demodulator's flags, so they can
  never again describe the same state in different words.

## 1.5.0

- **Channel numbers are now the ones the network asks for, across the whole line-up.** A cable network
  numbers every channel it carries in a table that only appears on some frequencies, so a channel found
  before that table turned up had no number at all. Numbers are now pooled as the scan goes and filled in
  backwards, which is the difference between a handful of numbered channels and a properly ordered list.
- **A channel carried twice is listed once.** Operators repeat channels on a second frequency; LENTA keeps
  the copy the network gave a number to, preferring an unscrambled one. SD and HD stay separate.
- **Scrambled channels arrive hidden.** They need the operator's card in a CAM, which a USB stick has no
  slot for, so they no longer clutter the grid — unhide them if you do have a way in.

## 1.4.10

- **The socket reading is now exact.** Naming the controller was not enough: plenty of boards wire their plain
  black sockets to the xHCI controller too, and those are not noisy. The check now reads the kernel's port
  pairing instead — a USB 3 receptacle carries a USB 2 port and a SuperSpeed port in one hole, and the kernel
  links the pair — so a black socket on an xHCI controller is correctly called a USB 2 socket and left alone.
- Inside a virtual machine the note now carries the one-liner to run on the host, which lists every socket on
  the machine and says which of them are USB 3 ones.

## 1.4.9

- **The tuner check knows when it is inside a virtual machine.** Under Proxmox, KVM, VMware or Hyper-V the USB
  controllers a guest sees are ones the hypervisor invented, so the socket reading added in 1.4.8 described
  emulated hardware and could send you chasing a socket that does not exist. It now says so plainly and tells
  you to read `lsusb -t` on the host instead, where the physical socket actually lives.

## 1.4.8

- **The tuner check names the socket the stick is in.** A USB 3 socket is driven by xhci_hcd, which offers one
  root hub at 480 Mbit/s and another at 5000, so a tuner negotiating 480 under an xhci controller is still
  sitting in a USB 3 socket — something an earlier note wrongly said could not be read from the system. It
  matters: USB 3 sockets and their leads radiate broadband noise straight across the band a tuner listens to.
  When the tuner is in one, the check says so and names the machine's plain USB 2 root hubs to move it to.

## 1.4.7

- The tuner check now reports **how the stick is attached**: the speed it negotiated, what it draws, whether it
  hangs off a port on the machine or an external hub, and any USB resets or enumeration errors the kernel logged.

## 1.4.6

- **The tuner check sweeps every band the tuner supports**, aerial and cable, instead of only the aerial.
  `--band aerial` or `--band cable` still narrows it. (LENTA's own scan always did both; only the check tool
  was one-sided.) The scan's progress now says which band it is in: "aerial UHF 29", "cable 514 MHz".
- **Signal readings are real now.** They were asked for through an interface today's drivers leave
  unimplemented — the Si2168 among them — so everything read 0%. LENTA now asks the way modern drivers
  answer, in dBm and dB, and says plainly when a driver reports nothing rather than printing a false zero.
- **A lock with nothing behind it is no longer called success.** Demodulators claim a lock on noise now and
  then; the check tool only counts a frequency that also carried a channel table, and says so when it doesn't.

## 1.4.5

- Fixed an empty Settings › Live TV page. The scan's internal stop switch was being sent to the browser along
  with the progress, and it cannot be written as JSON — so once a scan had run, the page's request failed and
  the page drew nothing. Only plain values reach the browser now.
- A failed request no longer leaves a blank page: it says what the server answered, with a *Try again* button.

## 1.4.4

- **A scan can be stopped.** While one runs there is now a **Stop** button; it ends at once, keeps what it found
  and lets go of the tuner.
- **Automatic scanning can be switched off** — *Scan a newly found tuner by itself*, in Settings › Live TV.
  Worth switching off while testing the tuner from the command line, since a scan holds the tuner.
- **A failed scan is no longer retried for ever.** Every attempt is written down, success or not, so the
  background check tries a tuner once instead of grabbing it again every minute.
- The tuner check steps past an input that is in use and tries the stick's other one, and when everything is
  busy it says so plainly (it used to blame the cable).

## 1.4.3

- The tuner check (`deploy/tv-check.py`) no longer says "it locks" after `--no-sweep`, when it never tried;
  it now says what it did find and how to run the real sweep.
- It reads the driver and its firmware from the system (sysfs, lsmod, /lib/firmware) instead of relying on
  kernel messages, which have usually scrolled away on a machine that has been up for a while — and it says
  how to bring those messages back (unplug the tuner, plug it in, `dmesg -T | tail`).

## 1.4.2

- **Live TV: one entry per tuner stick, not per input.** A twin tuner such as the WinTV-dualHD shows the kernel
  two frontends; they are one thing on the desk with one aerial lead, so LENTA now keeps one entry that lists
  both inputs and scans once. Entries left behind by the earlier way of counting are adopted or, when empty,
  removed — nothing to clean up by hand. A tuner that is unplugged is kept and marked, not deleted.
- Cable scanning used the wrong value for "work the modulation out yourself" (the kernel's QAM_AUTO is 6; LENTA
  sent 11, which means APSK-32), so a cable scan could never lock. The constants are now the kernel's own.
- A DVB-T2 lock is given 2.5 seconds instead of 1.6 — some demodulators need more than two — and the usual
  stream (PLP 0) is stated outright, which some chips want.

## 1.4.0

**Live TV — first step: finding tuners and channels** (Settings › Live TV)
- USB TV tuners are found by LENTA itself, every minute, and identified: the stick's own name over USB and the
  standards the chip reports (DVB-T, DVB-T2, DVB-C, DVB-S/S2, ATSC). A tuner that has never been scanned is
  scanned once, quietly, in the background. No driver is installed — Ubuntu's own are used.
- Aerial and cable scanning: the legal frequencies are tried (UHF 21–60, VHF 5–12, the European 8 MHz cable
  raster), DVB-T2 wherever DVB-T doesn't lock, and the usual cable symbol rates. The first lock normally ends
  the sweep — the stream's network table lists the rest, so LENTA follows the network instead of the band.
- From the broadcast itself: channel names, who provides each one, **the provider's own name** (the network
  name, e.g. *NURTS Digital*), **the channel numbers the provider asks for**, and radio and scrambled marks.
- Playlists in the same list: an m3u address or an Xtream Codes login, with their names, logos, groups and
  channel numbers.
- A new library type, **Live TV**, which asks for no folders and shows the channels found.
- Satellite tuners are detected and reported; their scan waits for the dish settings (LNB, DiSEqC), which come next.
- Talking to the tuner is done in pure Python through the kernel's DVB ioctls, so LENTA still installs no extra
  packages. The service account already belongs to the `video` group, which is what owns `/dev/dvb`.
- A check tool for when a scan finds nothing: `sudo /opt/lenta/deploy/tv-check.py` looks at the system, the
  driver's own messages (a missing firmware file shows up there), what each tuner reports, and then every
  frequency with its lock, strength and quality — using LENTA's own code, so what it sees is what LENTA sees.
- **Playing a channel is not in this version** — that is the next step.

## 1.3.1

- The **Redline** theme is now called **Netflix** (earlier entries below still call it Redline). Nothing about
  the look changed. Your saved choice and the server's default theme are renamed for you when LENTA starts,
  so nobody has to pick it again, and a page still open from before the update keeps working.
- **HBO Max** now has its menu as a bar along the top, like the Netflix theme, instead of down the left side.
  Its own colours stay: the bar shows the page through it until you scroll and then turns black, and the page
  you are on is white with a blue line under it. On phones and tablets both themes keep the bar at the bottom.
- The menu-on-top layout is now written once and shared by both themes (`html.topnav`), so they can't drift apart.

## 1.3.0

**New theme: HBO Max** (Settings › Appearance › Look)
- A pure black page with the brand's dark indigo glow, light rather than bold lettering, one blue accent
  (Glacier Beam #71B8F2 over Max Blue #002BE7), 8px corners and no shadows or frosted glass.
- The side menu stays a narrow strip of icons and slides open over the page when you point at it, the way
  hbomax.com behaves. On a keyboard it opens when the focus moves into it.
- The billboard fades into black with a blue beam behind the title; *Play* is white, the rest are outlined.
- Pictures get 8px corners and a thin white edge when pointed at; *Recently added* is a quiet outlined label.
- Phones and tablets get a flat black bar at the bottom with a blue mark on the page you are on. The Android
  app's status and navigation bars follow the theme as usual.
- LENTA's own Golos Text stands in for Max Sans, which isn't ours to ship, so Latin and Cyrillic both work.

## 1.2.5

**Android app 1.1.4**
- A video sideways really fills the screen: the picture now uses the strip beside the camera as well, so there is
  no black band down one side. The strip is given back when you leave the player.

**Web**
- Phones (Redline): the ⓘ and ⋮ buttons under the *Continue Watching* posters are gone. Hold a poster to open
  its menu instead.

## 1.2.4

**Redline on phones looks like the Netflix app**
- Header with the LENTA mark, the page name (Home, a library, Search, My List) and your
  libraries as chips underneath. It is see-through at the top, turns black as you scroll, and the chips slide
  away while you scroll down.
- The billboard is a framed poster card with the title's logo, a "Movie • genre" line, a white **Play** and a
  grey **My List** button. The page takes on the poster's colour at the top.
- Posters in every row and library. *Continue Watching for <you>* has a play circle on the poster and the red
  progress line. A long press on one of those posters opens its menu: details, play from the beginning,
  My List, mark as watched.
- A floating, rounded tab bar: Home, Libraries, Search, My LENTA (My List, Settings, sign out).
- Computers, tablets, sideways phones and the other themes are unchanged.

**Player (touch screens)**
- Spread two fingers on the video to zoom it to fill the screen, pinch to see the whole picture again (like Netflix).
  LENTA remembers your choice on that device.

## 1.2.3

**Android app 1.1.3**
- A video page always takes the whole screen, sideways with the bars hidden, and gives it back when you leave it.
  The app does this itself from the page address, so it no longer depends on the page asking for it.
- Full screen uses Android 11+'s own method too (swipe from the edge to see the bars for a moment).

**Web**
- Phones and tablets that report a mouse (several Samsung Galaxy models do) are recognised as touch screens. That
  phone was getting the computer layout: the player's ⋮ menu didn't open, the bar repeated the big buttons,
  and the hover preview popped up on taps.

## 1.2.2

**Android app 1.1.2** (`web/download/lenta.apk`; installs over earlier versions)
- Videos now really open in full screen, sideways, straight away. The app switches to full screen itself instead of
  asking the page to, which Android's web view refused unless you tapped first.
- The player's ⋮ menu, Playback settings and Speed now show over the video in full screen.
- No grey "play" picture before a video starts, whatever the server version.

**Web**
- The player uses the app's own full screen when it runs in Android app 1.1.2 or later.

## 1.2.1

**Android app 1.1.1** (`web/download/lenta.apk`; installs over 1.0.x and 1.1.0)
- Videos open in full screen, sideways. The player's ⋮ menu, Playback settings and other menus work in full screen.
- Home while a video plays: it goes on in a small picture-in-picture window. Closing that window stops the video.
- No more grey "play" picture before a video starts.
- HTTPS: LENTA's own certificate is accepted for your server, and `https://` addresses default to port 8443. Any other certificate problem is explained instead of showing a blank page.
- Follows LENTA when it moves to another port or to https on the same machine, and remembers the new address.
- Music and audiobooks keep playing with the screen off.
- The status and navigation bars take the colour of your theme.
- Everything new in LENTA 1.2 works in the app: the player bar, Playback settings, the Play queue, audiobooks and the Settings page.
- The build checks the app's code the way Android's verifier does before writing the APK.

**Web**
- One **Save** per settings page (top right, and bottom right with **Discard** while there are changes). **Reorder** appears only where there's more than one block.
- Phones and tablets: the player opens in full screen; menus, sheets and messages show in full screen too.
- Touch screens: the full-screen player's bar no longer repeats the big play and ±10 s buttons shown on the picture.

## 1.2.0

**New**
- **Audiobooks** library type.
  - Books are found in any folder layout: one file per book in a series folder, a folder of chapter files, `Author/Book` folders, or a single `.m4b`.
  - Book pages show the author, narrator, series, chapters and length.
  - Covers and descriptions come from Google Books and Open Library, with no key needed. Fix match and Edit metadata work for books, with Author, Narrator, Series and Number in series fields.
  - Playback offers speed, back 15 s and forward 30 s, and chapter jumps. Your place is saved on the server and books appear in *Continue watching*.
  - Book pictures have a Play button and a ⋮ menu. A Music library can be switched to Audiobooks and back.
- **Plex-style player bar**, the same for minimised videos, music, audiobooks and the full-screen player.
  - A time bar across the top with a preview picture.
  - Previous, back, play/pause, forward, next and stop.
  - ⋮, repeat, shuffle, settings, play queue and an upright volume bar.
  - The minimised video plays in the bar's picture. On desktop the page's scroll bar ends above the bar.
- **Playback settings** panel: quality, playback speed, audio stream, subtitles, subtitle colour, position and size, subtitle offset and auto play.
- **Play queue** for TV episodes: the episode playing and the ones after it.
- **HTTP and HTTPS side by side**, set up from *Settings › Network*. The certificate can be LENTA's own, an uploaded one (PEM, CRT+KEY or PFX) or files on the server (e.g. certbot). Each protocol has its own sign-in. `deploy/reset-network.sh` is the way back if a setting locks you out.
- **One Settings page** (the gear) with a sidebar for your settings and the server's; old *Server admin* links still work. Every page has its own *Reorder* layout.

**Improved**
- Season tabs on every show page instead of a dropdown for long shows.
- Music: repeat (all / one), shuffle and a play queue.
- While something plays in the player bar, the Home banner trailer and hover-preview trailers keep playing, but muted. Hover previews no longer disappear.
- In *Continue watching*, clicking a hover preview's picture resumes that title, even while something else plays.
- The main side menu folds while you are in Settings (not in the Redline theme).
- The library page has a ⋮ menu (scan, edit, change type) in every theme.

**Fixed**
- The Home banner trailer could start playing during a film.
- The Settings sidebar jumped back to the top after each click.
- New settings blocks were placed at the bottom of a saved layout and were easy to miss.
- Audio files in music and audiobook libraries are no longer reported as "No video files found".
