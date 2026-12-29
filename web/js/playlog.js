// What only the page can know about what is on, for the history (1.38.0, server/lenta/activity.py): how long the picture
// took to come, how often and how long it stood still, and what was pressed. It goes out with the check-in every page
// sends anyway (remote.js), a few words at a time. Nothing here may ever get in the way of playing.
let past = [];                                   // plays that are over, until the server has heard about them
let asked = askedFor();                          // what Jarvis opened this page for, if he did
let L = null;

/** Jarvis opens a film by loading LENTA at ?jarvis=<time>#/play/<id>. That stays in the address for as long as the tab
 *  lives, through every reload and every film chosen by hand afterwards, so it counts once: for that film, on that load. */
function askedFor() {
  const stamp = /[?&]jarvis=([^&]+)/.exec(location.search), film = /^#\/play\/((?:live\/)?\d+)/.exec(location.hash);
  if (!stamp) return '';
  try {
    if (localStorage.getItem('lenta.jarvisOpened') === stamp[1]) return '';
    localStorage.setItem('lenta.jarvisOpened', stamp[1]);
  } catch { return ''; }                         // it cannot be remembered, so it cannot be believed
  return film ? film[1] : '';
}

export function logOpen(play, what) {
  const first = !!asked && asked === what;
  L = { play, via: first ? 'jarvis' : '', began: Date.now(), startMs: 0, seenAt: null, moved: false, held: false, expect: true, stalls: 0, stallMs: 0, stallAt: 0, ran: 0, ranAt: 0,
    mode: '', quality: '', why: '', failed: '', events: [], from: null, jumpAt: 0 };
  asked = '';
}

export function logClose() {
  if (!L) return;
  stallEnds();
  past = past.concat([{ ...L, over: true }]).slice(-3);
  L = null;
}

export function logNote(what, detail = '') {
  if (!L || L.events.length >= 60) return;
  L.events.push({ t: Date.now(), what, detail: String(detail).slice(0, 80) });
}

/** How it is being sent, as the server says. */
export function logSent(info, quality) {
  if (!L || !info) return;
  L.mode = info.mode === 'copy' ? 'remux' : info.mode || '';
  L.quality = quality || '';
  L.why = info.reason || '';
}

export function logFailed(why) {
  if (!L) return;
  L.failed = why;
  logNote('failed', why);
}

/** A jump, a new stream: the picture stops because it was told to, and that is not a stall. */
export function logExpect(from, to) {
  if (!L) return;
  if (L.stallAt) L.stallAt = 0;
  L.expect = true;
  if (to === undefined || !L.moved) return;
  if (L.from === null) L.from = from;            // presses that come together are one jump
  clearTimeout(L.jumpAt);
  const mine = L;
  L.jumpAt = setTimeout(() => { if (L === mine && Math.abs(to - mine.from) >= 30) logNote('jump', `${Math.round(mine.from)}>${Math.round(to)}`); mine.from = null; }, 1500);
}

export function logPause(who) {
  if (!L) return;
  stallEnds();
  L.ranAt = 0;
  if (!L.moved) { L.held = true; return; }        // stopped before it ever ran: how long it took to start means nothing
  logNote('pause', who || '');
}

export function logResume() {
  if (L?.moved) logNote('resume');
}

export function logWaiting(paused) {
  if (L && L.moved && !L.expect && !paused && !L.stallAt) L.stallAt = Date.now();
}

function stallEnds() {
  if (!L?.stallAt) return;
  const ms = Date.now() - L.stallAt;
  L.stallAt = 0;
  if (ms < 400) return;                          // nobody sees that
  L.stalls++;
  L.stallMs += ms;
  logNote('wait', (ms / 1000).toFixed(1));
}

/** The picture is at `t` and running. */
export function logMoving(t) {
  if (!L) return;
  if (L.seenAt === null || t === L.seenAt) { L.seenAt = t; return; }
  L.seenAt = t;
  const now = Date.now();
  if (L.ranAt && now - L.ranAt < 2000) L.ran += now - L.ranAt;       // longer than that, it was not running
  L.ranAt = now;
  if (!L.moved) {
    L.moved = true;
    if (!L.held) L.startMs = Date.now() - L.began;
    logNote('picture', L.held ? '' : L.startMs);
  }
  L.expect = false;
  L.failed = '';
  stallEnds();
}

/** What the server has not heard yet, and what to do once it has. */
export function logTake() {
  const now = Date.now(), all = past.concat(L ? [L] : []);
  const out = all.map((l) => ({ play: l.play, over: !!l.over, via: l.via, ran_ms: Math.round(l.ran), start_ms: l.startMs || null, stalls: l.stalls, stall_ms: Math.round(l.stallMs), mode: l.mode, quality: l.quality,
    why: l.why, failed: l.failed, events: l.events.map((e) => [now - e.t, e.what, e.detail]) }));
  const sent = all.map((l) => [l, l.events.length]);
  return { log: out, heard() { sent.forEach(([l, n]) => { l.events.splice(0, n); past = past.filter((p) => p !== l); }); } };
}
