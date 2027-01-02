// Video player: direct play or HLS (hls.js), custom controls, subtitles, audio tracks, quality, up next.
import { api } from './api.js';
import { pauseMusic } from './music.js';
import { dockMount, dockRefresh, dockRegister, dockUnmount, dockUpdate } from './dock.js';
import { state } from './app.js';
import { langName, subtitleSearch, subtitleUpload } from './subtitles.js';
import { tvMode, tvNote } from './tv.js';
import { deviceName } from './remote.js';
import { logClose, logExpect, logFailed, logMoving, logNote, logOpen, logPause, logResume, logSent, logWaiting } from './playlog.js';
import { photoStep } from './views.js';
import { sameLang, startAudio } from './tracks.js';
import { avplayElement, avplayOffered, tvProfile } from './avplay.js';
import { $, $$, channels, fmtTime, html, icon, img, isTouch, mount, popMenu, restoreOverlays, toast } from './ui.js';


let P = null;
const QUALITIES = [['original', 'Original'], ['1080p', '1080p · 10 Mbps'], ['720p', '720p · 4 Mbps'], ['480p', '480p · 1.5 Mbps']];
// The same ceilings the server keeps in `transcode.QUALITIES`, and the same 1.3x allowance
// `api_playback.decide()` gives a bitrate. They have to agree: this decides what the menu offers,
// that decides what the server does with it, and when they disagree the menu promises a conversion
// the server then declines to make. `tests/test_quality_menu.py` compares the two files.
const QUALITY_LIMITS = { '1080p': [1080, 10_000_000], '720p': [720, 4_000_000], '480p': [480, 1_500_000] };
/** True when the file already sits inside this quality, so choosing it would re-encode nothing. */
function fitsQuality(v, f) {
  const t = QUALITY_LIMITS[v];
  if (!t || !f) return false;
  return (f.height || 0) <= t[0] && (f.bitrate || 0) <= t[1] * 1.3;
}
const store = {
  get: (k, d) => { try { return localStorage.getItem(`lenta.${k}`) ?? d; } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(`lenta.${k}`, v); } catch { /* private mode */ } },
};

export const playerOpen = () => !!P;

/** Whether to hand this film to the television's own player.
 *
 *  Off until it is switched on, deliberately. It cannot be tried anywhere but on a real set, so the
 *  first television to run it is the first thing that has ever run it; a setting that starts off means
 *  installing the app cannot take away a working player. Settings › About turns it on.
 */
export const useTvPlayer = () => avplayOffered() && state.prefs?.tv_player === '1';

function capabilities(forceHls) {
  // The television's player: what it can decode is not this engine's business, and asking the engine
  // would give the wrong answer by a wide margin. Samsung publish it per model year; tvProfile() looks
  // it up from the model the app's page read off the set.
  if (useTvPlayer()) {
    const p = tvProfile();
    if (p) return p;
  }
  const v = document.createElement('video');
  const can = (t) => v.canPlayType(t) !== '';
  const caps = { video: [], audio: [], containers: [], hdr: false };
  if (can('video/mp4; codecs="avc1.640028"')) caps.video.push('h264');
  if (can('video/mp4; codecs="hvc1.2.4.L153.B0"') || can('video/mp4; codecs="hev1.1.6.L93.B0"')) caps.video.push('hevc');
  if (can('video/webm; codecs="vp9"')) caps.video.push('vp9');
  if (can('video/mp4; codecs="av01.0.08M.08"')) caps.video.push('av1');
  if (can('audio/mp4; codecs="mp4a.40.2"')) caps.audio.push('aac');
  if (can('audio/mpeg')) caps.audio.push('mp3');
  if (can('audio/webm; codecs="opus"')) caps.audio.push('opus');
  if (can('audio/webm; codecs="vorbis"')) caps.audio.push('vorbis');
  if (can('audio/flac')) caps.audio.push('flac');
  if (can('audio/mp4; codecs="ac-3"')) caps.audio.push('ac3');
  if (can('audio/mp4; codecs="ec-3"')) caps.audio.push('eac3');
  if (!forceHls) {
    caps.containers.push('mp4');
    if (can('video/webm')) caps.containers.push('webm');
  }
  caps.hdr = window.matchMedia?.('(dynamic-range: high)').matches && caps.video.includes('hevc');
  Object.assign(caps, screenCeiling());
  return caps;
}

/** What this screen can manage, as opposed to which codecs it knows — the ceilings Samsung publish for
 *  each model year, above which they say playback "can stall". A stall, not an error: the file is
 *  handed over, nothing complains, and the picture never arrives. That is the shape of the fault
 *  reported on the 2017 set, and nothing in the browser can see it coming.
 *
 *  There is no API that reports a television's panel — it says 1920×1080 whatever it is — so this comes
 *  from Settings rather than from a guess. Nothing is sent until somebody states it, so a client that
 *  says nothing behaves exactly as every client did before 1.18.0.
 */
function screenCeiling() {
  const panel = tvMode() ? (state.prefs?.tv_panel || '') : '';
  // Samsung's own per-model-year video specifications, which agree from 2017 to 2024 on these two:
  // an FHD panel takes H.264 up to level 4.1 at 20 Mbps, a UHD panel up to level 5.1 at 60 Mbps.
  // No reference-frame ceiling is sent, because Samsung do not publish one and inventing a number
  // would refuse files for a reason nobody could check.
  if (panel === 'fhd') return { max_height: 1080, max_bitrate: 20_000_000, max_level: 41 };
  if (panel === 'uhd') return { max_height: 2160, max_bitrate: 60_000_000, max_level: 51 };
  return {};
}

// ---------------------------------------------------------------- open / close
// A live channel: the same player, without the parts a film has and a broadcast does not —
// no position to remember, nothing to seek back to, no next episode, no subtitles of our own.
/** Whether to let the television play the playlist itself rather than hls.js.
 *
 *  A TV decodes HLS in hardware. hls.js does the same job in JavaScript — reading every MPEG-TS segment
 *  and rewriting it for the browser's media engine — on a processor built for a fraction of that work.
 *  On a desktop the cost is invisible; on a television it is the whole experience, and live TV is the
 *  worst case because the remuxing never stops. A saturated main thread also stops answering the remote
 *  control, which makes the set look broken rather than busy.
 *
 *  So on a TV that can play the playlist itself, it does. Everywhere else hls.js stays in charge,
 *  because its error handling and recovery are better than a bare video element's.
 *
 *  A set that claims HLS and then cannot play it is remembered for the rest of the session, so the
 *  fallback is paid for once rather than at the start of every film and every channel.
 */
let nativeHlsBroken = false;

/** hls.js, fetching it first if the page did not. Resolves to null if it cannot be had.
 *
 *  On a television the page deliberately leaves the library out, because half a megabyte of JavaScript
 *  has to be read and compiled before the app can draw anything and the set can usually play HLS
 *  without it. If it turns out it cannot, this is how the library arrives — once, on demand.
 */
let hlsArriving = null;

function ensureHls() {
  if (window.Hls) return Promise.resolve(window.Hls);
  if (!window.LENTA_HLS_SRC) return Promise.resolve(null);
  if (!hlsArriving) {
    hlsArriving = new Promise((done) => {
      const tag = document.createElement('script');
      tag.src = window.LENTA_HLS_SRC;
      tag.onload = () => done(window.Hls || null);
      tag.onerror = () => done(null);
      document.head.appendChild(tag);
    });
  }
  return hlsArriving;
}

function playsHlsItself(video) {
  if (nativeHlsBroken) return false;
  try { return tvMode() && video.canPlayType('application/vnd.apple.mpegurl') !== ''; } catch { return false; }
}

/** Watch a set that said it could play this, and hand over to hls.js if no picture arrives.
 *
 *  canPlayType is the set's opinion, not a promise. Some report an error when they cannot cope, which is
 *  easy to act on; others simply sit on a black screen and say nothing at all, which is not. So both are
 *  treated the same way: within a few seconds there must be a picture, and if there is not, the library
 *  takes over and this set is not asked again.
 *
 *  What counts as a picture is readyState, not currentTime: a film resumed half way through has a
 *  position straight away and may still never decode a frame, and seeking sets the position too. Having
 *  a frame ready to show is the thing actually being tested, so that is what is asked.
 *
 *  @param video   the element that was given the playlist
 *  @param still   whether this attempt is still the current one (the player may have been closed since)
 *  @param retry   load it again, now that native playback is known not to work
 */
function watchNative(video, still, retry) {
  let done = false;
  const giveUp = () => {
    if (done) return;
    done = true;
    if (!still() || video.readyState >= 2) return;           // HAVE_CURRENT_DATA: there is a frame
    nativeHlsBroken = true;
    retry();
  };
  const timer = setTimeout(giveUp, 12000);
  video.addEventListener('error', () => { clearTimeout(timer); giveUp(); }, { once: true });
}

export async function openLiveChannel(channelId, opts = {}) {
  return openPlayer(channelId, { ...opts, live: true });
}

/** Go to something to play. With something playing full screen it takes that one's place in the browser's history, as the
 *  next episode does: closing it goes back to the page they were chosen from. Until 1.37.0 it went back to the one before,
 *  which started again — flip through five channels, and Back led through all five; "stop" from Jarvis put on another. */
export function playAt(hash) {
  if (hash === location.hash) return;
  if (P && !P.mini && location.hash.startsWith('#/play/')) { P.handOver = true; location.replace(hash); } else location.hash = hash;
}

export async function openPlayer(itemId, opts = {}) {
  if (P?.handOver) opts = { ...opts, returnTo: P.returnTo };
  if (P) teardown('stopped', { quiet: true });      // another film replaces this one: still playing
  pauseMusic();
  window.dispatchEvent(new CustomEvent('lenta:playback'));
  const root = $('#player-root');
  const returnTo = opts.returnTo;
  P = {
    itemId, root, info: null, hls: null, offset: 0, sessionId: null, cues: [], subtitleKey: null, burnedKey: null, subDelay: 0,
    audioIndex: null, quality: store.get('quality', 'original'), fileId: opts.file ? Number(opts.file) : null,
    playId: Math.random().toString(36).slice(2), lastReport: 0, idleTimer: null, panel: null, stats: false,
    upNextDismissed: false, forceHls: false, returnTo, raf: 0, seeking: false, loadSeq: 0,
    live: opts.live ? { channelId: itemId, feedId: null, token: '', channel: null } : null,
  };
  logOpen(P.playId, (P.live ? 'live/' : '') + itemId);
  const touch = isTouch();
  mount(root, html`<div class="player ${touch ? 'touch' : ''}${opts.live ? ' live' : ''}" id="player">
    <video id="pv" playsinline preload="auto" poster="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"></video>
    <div class="subtitle-layer" id="psub"></div>
    <div class="seek-flash left" id="pflash-l"></div><div class="seek-flash right" id="pflash-r"></div><div class="zoom-flash" id="pzoom"></div>
    <div class="chrome">
      ${touch ? html`<div class="transport" id="ptransport">
        <button class="pbtn" data-a="back10" aria-label="Back 10 seconds" ${opts.live ? 'hidden' : ''}>${icon('replay10')}</button>
        <button class="pbtn huge" data-a="toggle" id="pplay2" aria-label="Play">${icon('play')}</button>
        <button class="pbtn" data-a="fwd10" aria-label="Forward 10 seconds" ${opts.live ? 'hidden' : ''}>${icon('fwd10')}</button></div>` : ''}
      <div class="top">
        <button class="pbtn" data-a="minimize" aria-label="Minimize player" title="Minimize: keep watching while you browse">${icon('chevron')}</button>
        <span class="grow"></span>
        <button class="pbtn hide-sm" data-a="stats" aria-label="Playback info" title="Playback info">${icon('stats')}</button>
        <button class="pbtn" data-a="fullscreen" id="pfs" aria-label="Full screen" title="Full screen">${icon('fullscreen')}</button></div>
      <div class="center" id="pc"><div class="spinner"></div></div>
      <div class="bottom" id="pdock"></div>
    </div>
    <div id="ppanel-root"></div><div id="pstats-root"></div><div id="pupnext-root"></div>
    <button type="button" class="skip-intro" id="pskip" hidden></button>
  </div>`);
  // The television's own player, when the app offers it and this film is not a live channel. It is
  // not an element: it is the set's decoder, driven over the app bridge and shaped like one. A film
  // it refuses falls back to the element below, which is why the element is still in the page.
  const tvPlayer = (!opts.live && useTvPlayer()) ? avplayElement($('#player')) : null;
  const video = tvPlayer || $('#pv');
  if (tvPlayer) $('#pv').hidden = true;
  P.tvPlayer = tvPlayer;
  P.video = video;
  // iPhone Safari can't put a page element in full screen; the player already fills the screen there.
  if (!appFs() && !document.fullscreenEnabled && !document.webkitFullscreenEnabled) $('#pfs').hidden = true;
  video.volume = Number(store.get('volume', '1'));
  video.muted = store.get('muted', '0') === '1';
  wire();
  if (touch && store.get('zoom', '0') === '1') setZoom(true, true);
  P.dock = dockMount($('#pdock'), VIDEO);
  applySubStyle();      // the controls: the same bar as the one at the bottom of the screen
  document.documentElement.classList.add('player-open');      // the page behind can't scroll (no scrollbar)
  if (opts.mini) minimizePlayer({ navigate: false });
  // phones and tablets (and the Android app): the player opens in full screen, sideways, like a video app
  else if (appFs()) setAppFull(true);
  else if (touch && root.querySelector('.player').requestFullscreen) act('fullscreen');

  if (P.live) return loadLive(Number(opts.at) || null);

  const mine = P;
  let detail;
  try {
    detail = await api.get(`/api/items/${itemId}`);
  } catch (err) { return P === mine && showMessage("This title can't be played", err.message); }
  if (P !== mine) return;            // closed, or replaced by another film, while we asked — even the same one
  P.detail = detail;
  const has = (id) => id && (detail.files || []).find(f => f.id === id);
  const file = has(P.fileId) || has(detail.chosen?.file_id) || detail.files?.[0];      // the version picked for it (1.39.0)
  if (!file) return showMessage('No playable file', 'This title has no video file in the library.');
  P.fileId = file.id;
  loadTrick(file.id);
  if (detail.kind === 'episode') loadSegments(file.id);
  const choice = chooseTracks(file, detail.chosen?.audio);
  if (choice.audio && choice.audio.index !== file.audio[0]?.index) P.audioIndex = choice.audio.index;
  let start = 0;
  if (opts.start != null) start = Number(opts.start) || 0;
  else if (!opts.restart && detail.progress && !detail.progress.completed) start = detail.progress.position || 0;
  if (opts.paused) { P.restoredPaused = true; P.pauseWho = 'restore'; }   // put back by LENTA, not chosen
  await load(start, { keepPaused: !!opts.paused });
  if (!opts.paused) checkStartedMoving(P);
  if (choice.subtitle) selectSubtitle(choice.subtitle.key);
  else if (choice.download) autoDownload(file, choice.download);
}

// Tracks: the soundtrack picked by hand for this title, and otherwise the user's Settings: preferred audio language,
// subtitle mode and subtitle language.
function chooseTracks(file, picked) {
  const prefs = state.prefs || {};
  const subs = file.subtitles || [];
  const auto = prefs.auto_tracks !== '0';
  const chosenAudio = startAudio(file, picked, prefs);
  const mode = auto ? prefs.subtitle_mode || 'forced' : 'forced';
  const subLang = prefs.subtitle_lang || chosenAudio?.lang || '';
  const forced = subs.find(s => s.forced && sameLang(s.lang, chosenAudio?.lang || subLang)) || null;
  let full = mode === 'always' || (mode === 'foreign' && subLang && chosenAudio && !sameLang(chosenAudio.lang, subLang));
  if (mode === 'off') return { audio: chosenAudio, subtitle: null };
  if (!full) return { audio: chosenAudio, subtitle: forced };
  const inLang = subs.filter(s => !s.forced && sameLang(s.lang, subLang));
  const best = inLang.find(s => s.text && !s.hearing_impaired) || inLang.find(s => s.text) || inLang[0];
  if (best) return { audio: chosenAudio, subtitle: best };
  const canFetch = auto && prefs.subtitle_autodownload === '1' && state.features?.subtitles_online && subLang;
  return { audio: chosenAudio, subtitle: forced, download: canFetch ? subLang : null };
}

// A soundtrack picked by hand, wherever that was done: it is kept for this film (for an episode, its show), so the next
// start has it too (1.39.0). `a` is null for "as in Settings".
function useAudio(a) {
  const file = currentFile();
  const to = a || startAudio(file, null, state.prefs || {});
  P.audioIndex = !to || to.index === file?.audio[0]?.index ? null : to.index;
}
function keepAudio(a) {
  api.put(`/api/items/${P.itemId}/tracks`, { audio_index: a.index, file_id: P.fileId }).catch(() => { /* it still plays */ });
}
/** The title's page changed what is played while the film runs in the bar at the bottom: follow it from where it stands. */
export function tracksChanged(itemId, { audio, fileId }) {
  if (!P || P.live || P.itemId !== itemId || !P.info) return;
  const at = position();
  if (fileId !== undefined) {
    if (fileId !== P.fileId) openPlayer(itemId, { mini: P.mini, file: fileId, start: at, returnTo: P.returnTo, paused: P.video.paused });
    return;
  }
  useAudio(audio);
  if ((P.audioIndex ?? currentFile()?.audio[0]?.index) !== P.info.audio_index) load(at, { keepPaused: P.video.paused });
}

async function autoDownload(file, language) {
  const itemId = P.itemId;
  try {
    const r = await api.post('/api/subtitles/auto', { item_id: itemId, file_id: file.id, language });
    if (!P || P.itemId !== itemId || !r.subtitle) {
      if (r.status === 'error' && r.message) toast(`Subtitles: ${r.message}`, 'error');
      return;
    }
    file.subtitles.push(r.subtitle);
    selectSubtitle(r.subtitle.key);
    toast(`${langName(language)} subtitles downloaded${r.hash_match ? ' (exact match for this file)' : ''}`);
  } catch { /* playback goes on without them */ }
}

// 1.26.6 — a remote `subtitles` command with search "online", when the film has no track in that language:
// the same search and download as Subtitles › Search online… › Download, best result first (an exact match
// for this file, then not machine-translated, then the most downloads — the server's own order), and the
// outcome told back to whoever asked. Jarvis, 14 Nov: "set Bulgarian subtitles" on an episode with English only.
const ONLINE_REASON = { none: 'not_found', disabled: 'online_off', limit: 'limit', rejected: 'rejected' };
// This page's list of a file's subtitles, brought up to date with the server's (another tab, another
// browser, a download by hand may have added to it since the page loaded the title).
async function rereadSubtitles(file) {
  const itemId = P.itemId;
  const fresh = await api.get(`/api/items/${itemId}`).catch(() => null);
  if (!P || P.itemId !== itemId) return;
  const now = (fresh?.files || []).find(f => f.id === file.id);
  if (now) file.subtitles = now.subtitles;
}

async function fetchSubtitles(file, language, no, yes, next = false) {
  const itemId = P.itemId;
  let r;
  try {
    r = await api.post('/api/subtitles/auto', { item_id: itemId, file_id: file.id, language, ...(next ? { next: true } : {}) });
  } catch {
    return { ...no(), reason: 'unreachable' };
  }
  if (!P || P.itemId !== itemId) return { ...no(), reason: 'film_changed' };   // another film started meanwhile
  if (r.status === 'existing') {
    // 1.26.7: the server has a track in this language that this page's list has not caught up with — one
    // added after the page loaded the title (another browser, another tab). Read the list again and use it.
    await rereadSubtitles(file);
    if (!P || P.itemId !== itemId) return { ...no(), reason: 'film_changed' };
    const subs = (file.subtitles || []).filter(x => sameLang(x.lang || x.language, language));
    const pick = subs.find(x => !x.forced && !x.image) || subs.find(x => !x.forced) || subs[0];
    if (!pick) return { ...no(), reason: 'not_listed' };
    await selectSubtitle(pick.key);
    return { ...yes(), source: 'track' };
  }
  if (r.status === 'downloaded' && r.subtitle) {
    file.subtitles.push(r.subtitle);
    await selectSubtitle(r.subtitle.key);
    toast(`${langName(language)} subtitles downloaded${r.hash_match ? ' (exact match for this file)' : ''}`);
    return { ...yes(), source: 'online', release: r.release || null,
             downloads: typeof r.downloads === 'number' ? r.downloads : null, exact: !!r.hash_match,
             ...(typeof r.tried === 'number' ? { tried: r.tried, of: r.of } : {}) };
  }
  if (r.status === 'none_left') {
    toast(`${langName(language)}: every subtitle found online has been tried`);
    return { ...no(), reason: 'none_left', of: typeof r.of === 'number' ? r.of : null };
  }
  if (r.status === 'error' && r.message) toast(`Subtitles: ${r.message}`, 'error');
  const reason = r.status === 'error' ? (ONLINE_REASON[r.reason] || 'unreachable') : ONLINE_REASON[r.status];
  return { ...no(), reason: reason || 'unreachable' };       // an online search never fails without saying why
}

// ---- surviving a refresh, and a closed tab -----------------------------------------------------------
// Pressing refresh — or closing the tab and coming back — used to throw the film away: the bar went with
// the page, and finding your place again meant going back to the title and pressing Resume. A browser
// keeps nothing of a <video> across a page load, so what is kept is the little it takes to build one
// again: which title, which file, and where it had got to.
//
// It is kept in localStorage, which outlives the tab. That raises three questions a per-tab store would
// never have asked, and each is answered here rather than left to luck:
//
//   * Whose is it? The record carries the user it belongs to. A household shares a browser, and the next
//     person to sign in should not be handed what the last one was watching.
//   * Is another tab already showing it? Each tab stamps the record with an id of its own. A tab that
//     finds somebody else's stamp asks out loud — one key written to localStorage, which every other tab
//     of this browser is listening for — and any tab actually showing the film answers within a moment.
//     An answer means leave it alone; silence means nobody has it and this tab may pick it up. Asking
//     beats guessing from a timestamp: a tab that is closed stops answering at once, so closing one and
//     opening another carries the film straight across, while two tabs open together never fight over it.
//   * How old is too old? A day. Past that it is not where you left off, it is last week, and Continue
//     watching is the right place to pick it up from.
//
// What comes back is paused, because a page that starts making noise on its own is not what anybody
// opening it asked for. Live TV is not kept at all: a broadcast has no position to come back to, and the
// tuner was handed back when the page went away.
const KEEP = 'lenta.miniPlayer';
const TAB = 'lenta.tab';
const PING = 'lenta.miniAsk';           // "is anybody showing this?"  —  written to be heard, not read
const PONG = 'lenta.miniYes';           // "I am"
const STALE = 24 * 60 * 60 * 1000;      // older than this is not "where I left off" any more
const keep = {
  read() { try { return JSON.parse(localStorage.getItem(KEEP) || 'null'); } catch { return null; } },
  write(v) { try { localStorage.setItem(KEEP, JSON.stringify(v)); } catch { /* private mode */ } },
  clear() { try { localStorage.removeItem(KEEP); } catch { /* private mode */ } },
};

/** This tab's own id: made once, kept in the one store that belongs to a tab and dies with it. */
function tabId() {
  try {
    let id = sessionStorage.getItem(TAB);
    if (!id) { id = Math.random().toString(36).slice(2); sessionStorage.setItem(TAB, id); }
    return id;
  } catch { return 'single'; }           // private mode: behave as though there is only one tab
}

// Answer the question, but only while actually showing the film. A storage event is raised in every
// other tab of this browser and never in the one that wrote it, which is exactly the conversation
// wanted here. The value is the time, so that two questions in a row are two different values and
// each one is heard.
window.addEventListener('storage', (e) => {
  if (e.key !== PING || !P || !P.mini) return;
  try { localStorage.setItem(PONG, String(Date.now())); } catch { /* private mode */ }
});

/** Ask the other tabs whether one of them is showing the mini player, and give them a moment to say so. */
function anotherTabHasIt() {
  return new Promise((resolve) => {
    let answered = false;
    const hear = (e) => { if (e.key === PONG) answered = true; };
    window.addEventListener('storage', hear);
    try { localStorage.setItem(PING, String(Date.now())); } catch { resolve(false); return; }
    setTimeout(() => { window.removeEventListener('storage', hear); resolve(answered); }, 300);
  });
}

/** Write down where the mini player has got to, and that this tab is the one holding it. */
function keepMini() {
  if (!P || !P.mini || P.live || !P.info) return;
  P.keptAt = Date.now();
  keep.write({ item: P.itemId, file: P.fileId, at: position(), user: state.user?.id ?? null,
               tab: tabId(), saved: Date.now() });
}

/** Nothing to come back to: the player was closed, or opened out to the full screen. */
function forgetMini() { keep.clear(); }

// The page going away is the last chance to write down exactly where it had got to, and the moment it
// matters most — refreshing and closing a tab are both precisely this event. The timer in updateTime()
// stays as well, for the times this never arrives: a tab killed for memory, a television cut off at
// the wall.
window.addEventListener('pagehide', keepMini);
document.addEventListener('visibilitychange', () => { if (document.hidden) keepMini(); });

/** Put back the mini player, paused, after a refresh or a closed tab.
 *  Does nothing if a player is already open — a refresh of the full-screen player is the router's. */
export async function restoreMiniPlayer() {
  const k = keep.read();
  if (!k || !k.item || playerOpen()) return false;
  if (Date.now() - (k.saved || 0) > STALE) { keep.clear(); return false; }   // last week, not last minute
  if (k.user != null && state.user && k.user !== state.user.id) return false;   // somebody else's film
  // Another tab of this browser is showing it right now: leave the film where it is playing.
  if (k.tab !== tabId() && await anotherTabHasIt()) return false;
  keep.clear();        // one attempt: a title that will not play must not come back at every refresh
  await openPlayer(k.item, { mini: true, file: k.file, start: k.at, paused: true,
                             returnTo: location.hash || '#/' });
  return playerMini();
}

// ---- "play" means playing (1.26.14) ---------------------------------------------------------------------
// Every pause LENTA makes says who asked for it. A pause that arrives without a name was not asked for by
// anyone — the television or the browser did it — and is answered by playing again (see guardPause).
function pauseBy(who) {
  if (!P || !P.video) return;
  P.pauseWho = who;
  P.video.pause();
}
const AUTO_RESUMES = 3;                 // a set that keeps pausing by itself is not fought forever …
const AUTO_WINDOW = 60000;              // … at most this many restarts a minute, then it is reported
function guardPause() {
  if (!P || !P.video) return;
  const v = P.video, small = document.documentElement.classList.contains('pip');
  if (!v.paused || v.ended || P.pauseWho || (P.live && !small)) return;
  // In the background: not ours to restart. The app's small window is the background too, although the page counts as visible there:
  // the phone paused this because another app took the sound, and taking it back stopped that app (YouTube, 2 Jan 2027).
  if (document.hidden || small) { P.pauseWho = 'hidden'; if (small) playWhenQuiet(); return; }
  const now = Date.now();
  P.autoResumes = (P.autoResumes || []).filter(t => now - t < AUTO_WINDOW);
  if (P.autoResumes.length >= AUTO_RESUMES) { P.pauseWho = 'device'; tvNote('play', 'paused by the device, again — left for the remote'); return; }
  P.autoResumes.push(now);
  tvNote('play', 'paused by nobody — playing again');
  playNow();
}
// Vlad, 2 Jan 2027: "once youtube clip is paused or stopped Lenta must continue the playing right away". Android never says that the other
// app is done, so the page asks the app (1.3.2) whether anything else is to be heard. Between two clips YouTube is silent for about half
// a second (0.6 s seen on a phone), hence 1.5 s of silence; and longer when nothing was heard yet, because the clip may still be loading.
// LENTA's own sound counts too, for 10 s after a pause (the WebView keeps its player open: 10.0 s, measured six times). Waiting for that
// made LENTA stand still after a short clip (Vlad, 2 Jan), so app 1.3.3 also counts the players: two are ours and the other app's, one is ours.
const OWN_TAIL = 10000;
function playWhenQuiet() {
  const phone = window.LentaApp;
  if (!phone || typeof phone.otherSound !== 'function') return;      // an older app: the button plays it
  const mine = P, STEP = 300, since = mine.pausedAt || Date.now(), counts = typeof phone.sounds === 'function';
  let quiet = 0, heard = false, twice = 0, last = true;
  const busy = () => {
    const t = Date.now() - since, n = counts ? phone.sounds() : 0;
    if (!counts || t > OWN_TAIL + 600) { last = phone.otherSound(); if (last && t > 1200) heard = true; return last; }
    if (n > 1) { twice++; last = true; if (twice > 1) heard = true; }
    else if (!n || (heard && t < OWN_TAIL - 400)) last = false;      // one left, and ours is still open: the other app is silent
    return last;                                                       // around the moment ours closes: what it was before
  };
  clearInterval(mine.quietTimer);
  mine.quietTimer = setInterval(() => {
    if (P !== mine || mine.pauseWho !== 'hidden' || !mine.video.paused) { clearInterval(mine.quietTimer); return; }      // played, or paused by somebody
    if (busy() || document.hidden) { quiet = 0; return; }              // hidden: the screen is off, nothing starts to play in the dark
    quiet += STEP;
    if (quiet < (heard ? 1500 : 5000)) return;
    clearInterval(mine.quietTimer);
    tvNote('play', 'the other app is silent — playing again');
    playByHand();
  }, STEP);
}
// After a film is started, look once that it really got going: a start the engine ignored, or a picture
// that never moved, is a pause nobody asked for (the 2017 set after a cold start, 18 Nov).
function checkStartedMoving(mine) {
  setTimeout(() => {
    if (P !== mine || P.live || P.pauseWho || P.restoredPaused) return;
    const v = P.video;
    const before = v.currentTime;
    setTimeout(() => {
      if (P !== mine || P.pauseWho || P.restoredPaused) return;
      if (v.paused || v.currentTime <= before + 0.2) { tvNote('play', 'started but not moving — starting it again'); playNow(); }
    }, 2000);
  }, 6000);
}
// Vlad, 18 Nov: "it can never be paused unless I said pause", after the living-room TV (the 2017 set) stood
// paused through two starts and two play commands that all answered "ok". So asking for play is no longer
// enough: playNow() asks, then watches the position move. If it does not move, the stream is built again
// where it stood (what a stalled element needs) and watched again. Only a moving picture counts as playing,
// and the answer says which happened. Every request to play — a remote `play`, a remote `open` of the film
// already here, a link to it — goes through this, so none of them can quietly leave the film standing.
function moving(v, ms) {
  return new Promise(resolve => {
    const from = v.currentTime, until = Date.now() + ms;
    (function look() {
      if (!P || P.video !== v) return resolve(false);
      if (!v.paused && v.currentTime > from + 0.2) return resolve(true);
      if (Date.now() > until) return resolve(false);
      setTimeout(look, 150);
    })();
  });
}

function playByHand() {
  if (!P) return;
  P.pauseWho = null;
  P.restoredPaused = false;
  if (goOnFromPause()) return;
  const r = P.video.play();
  if (r && r.catch) r.catch(() => {});
}
const askPlay = (v) => { try { const r = v.play(); if (r && r.catch) r.catch(() => {}); } catch { /* refused: watched below */ } };

export async function playNow() {
  if (!P || !P.video) return false;
  P.restoredPaused = false;
  P.pauseWho = null;
  const v = P.video;
  if (!goOnFromPause()) askPlay(v);
  if (await moving(v, P.live?.going ? 15000 : 3000)) return true;
  if (!P || P.live) return !!P && !P.video.paused;
  // Asked and not moving: a stalled element, a stream that never started, a decoder that froze. Build the
  // stream again at the same place — load() plays when it is not told to keep paused — and look again.
  // 1.38.5: when it was handed over untouched, the same stream again would only stand still again.
  if (P.mode === 'remux' && !P.shownOnce) P.convert = true;
  await load(position(), { keepPaused: false });
  if (!P) return false;
  askPlay(P.video);
  return moving(P.video, 10000);
}

/** The router found the film asked for already open: bring it up, and play it unless the request was
 *  only the player's own "open out to full screen" (that keeps whatever the person chose). */
export function playRouteSameItem() {
  if (!P) return;
  const fromExpand = !!P.expandNav;
  P.expandNav = false;
  expandPlayer({ navigate: false });
  if (!fromExpand && (P.video.paused || P.restoredPaused)) playNow();
}

// ---- mini player (like Plex): the video goes on in the bar at the bottom while you browse ----------------------------
export const playerMini = () => !!P?.mini;
export const playerIsLive = () => !!P?.live;
export const playerItem = () => P?.itemId ?? null;

// ---- remote control (remote.js, 1.25.0) --------------------------------------------------------------
// What this page is doing, for the heartbeat: ids, seconds and language codes only.
// 1.26.0 adds the tracks on offer and in use, whether an intro can be skipped now, the volume and the
// size, so an assistant can answer "Bulgarian subtitles" without guessing what the file has.
export function remoteStatus() {
  if (!P || !P.video) return { item_id: null, channel_id: null, state: 'idle', position_s: 0, duration_s: 0 };
  const v = P.video;
  // 1.26.14: "playing" only while the position moves. An element that is not paused but stands still
  // (frozen, starved, stuck) is reported as buffering — never as playing — so what Jarvis reads is what
  // the screen shows. 12:39:43 on 18 Nov said "playing" over a picture standing still.
  const now = Date.now();
  if (P.seenT !== v.currentTime) { P.seenT = v.currentTime; P.movedAt = now; }
  const still = !v.paused && now - (P.movedAt || 0) > 2500;
  const state = v.paused ? 'paused' : (still || v.readyState < 3 || P.loading ? 'buffering' : 'playing');
  const common = { volume: Math.round(v.volume * 100) / 100, muted: !!v.muted, small: !!P.mini };
  if (P.live) return { item_id: null, channel_id: P.live.channelId, state, position_s: 0, duration_s: 0, ...common };
  const file = currentFile();
  const lang = (t) => (t && (t.lang || t.language)) || null;
  const audioIdx = P.info?.audio_index ?? file?.audio?.[0]?.index;
  const sub = (file?.subtitles || []).find(x => x.key === P.subtitleKey);
  const t = position();
  const it = P.intro;
  return {
    item_id: P.itemId, channel_id: null, state, position_s: t, duration_s: duration(), ...common,
    audio: lang((file?.audio || []).find(a => a.index === audioIdx)),
    audio_options: (file?.audio || []).map(lang).filter(Boolean),
    subtitles: lang(sub),
    subtitle_options: (file?.subtitles || []).filter(x => !x.forced).map(lang).filter(Boolean),
    can_skip_intro: !!it && t >= it.start - 0.5 && t < it.end - 1.5,
    has_next: !!P.info?.next_id,
    quality: P.quality || null,
    // 1.26.14: while paused, who did it — so a film standing paused can always be explained
    paused_by: v.paused ? (P.pauseWho || (v.ended ? 'stop' : 'device')) : null,
  };
}

/** Put a channel on and stay with it until it plays, or until it is known that it will not, and why (1.37.0). `open` without
 *  `confirm` still answers as soon as it is asked, and to Jarvis a channel that was refused looked like one that was on. */
async function openChannelNow(id) {
  const no = (reason) => ({ ok: false, position_s: null, reason });
  const here = () => !!P?.live && P.live.channelId === id;
  if (!here()) playAt(`#/play/live/${id}`);
  else {                                                         // it is this one already: small, paused, or it did not start last time
    if (P.mini) expandPlayer({ navigate: false });
    if (P.live.failed) act('retry');
    else if (P.video.paused) { P.pauseWho = null; askPlay(P.video); }
  }
  const began = Date.now();                                      // by the clock: a page in the background counts slowly
  let came = here(), last = -1, moved = 0, stood = 0;
  while (Date.now() - began < 75000) {
    await new Promise((r) => setTimeout(r, 250));
    if (!here()) {
      if (came || location.hash !== `#/play/live/${id}`) return no('moved_on');
      if (Date.now() - began > 20000) break;
      continue;
    }
    came = true;
    if (P.live.failed) return no(P.live.failed);
    const v = P.video;
    if (!v.paused && v.currentTime > last && v.readyState > 2) moved += last < 0 ? 0 : 1;
    last = v.currentTime;
    if (moved > 3) return { ok: true, position_s: null };
    stood = v.paused && v.readyState > 2 ? stood + 1 : 0;        // it is there, and the browser will not start it by itself
    if (stood > 20) return no(P.pauseWho ? 'moved_on' : 'stalled');
  }
  return no('not_started');
}

// Carry out one command from another device. Every action goes through what the player's own buttons
// call, so a remote pause saves the position exactly as pressing pause does (the `pause` listener).
// Answers { ok, position_s }: where the film was when it was done, so it can be carried elsewhere.
export async function remoteCommand(c) {
  const at = () => (P && !P.live ? Math.round(position() * 10) / 10 : null);
  const no = () => ({ ok: false, position_s: at() });
  const yes = () => ({ ok: true, position_s: at() });
  // 1.26.12: nothing is playing here (or it is live TV, which has one track of each) — said, not left blank.
  const notPlaying = () => ({ ...no(), reason: 'not_playing' });
  try {
    switch (c.action) {
      case 'open': {
        if (c.target === 'channel' && c.confirm) return openChannelNow(Number(c.channel_id));
        if (c.target === 'channel') { playAt(`#/play/live/${c.channel_id}`); return { ok: true, position_s: null }; }
        if (c.target === 'photos') { location.hash = `#/item/${c.item_id}?photo=first`; return { ok: true, position_s: null }; }
        if (c.target === 'page') {
          // 1.26.5 — a LENTA page (the server checked and rewrote it). A film playing full screen goes to
          // the mini player and carries on: being shown a list is not being asked to stop watching.
          if (typeof c.page !== 'string' || !c.page.startsWith('#/')) return { ok: false, position_s: null };
          if (P && !P.mini) minimizePlayer({ navigate: false });
          location.hash = c.page;
          return { ok: true, position_s: null };
        }
        // 1.26.14: the film is already here (put back paused after a restart, or paused) — play it,
        // and say whether it really plays. Before, this went through the address alone: the router
        // only opened it out to full screen and left it standing paused.
        if (P && !P.live && P.itemId === Number(c.item_id) && c.position_s == null) {
          if (P.mini) expandPlayer({ navigate: false });
          if (location.hash.split('?')[0] !== `#/play/${c.item_id}`) {
            P.expandNav = true;
            location.hash = `#/play/${c.item_id}`;
          }
          return (await playNow()) ? yes() : { ...no(), reason: 'stalled' };
        }
        const t = c.position_s != null ? `?t=${Math.floor(c.position_s)}` : '';
        const target = `#/play/${c.item_id}${t}`;
        // An address already showing this is no change, so no hashchange — and nothing at all would
        // happen (the second start at 12:38:03). Say it happened.
        if (location.hash === target) window.dispatchEvent(new Event('hashchange'));
        else playAt(target);
        return { ok: true, position_s: c.position_s ?? null };
      }
      case 'pause':
        if (!P) return { ok: false, position_s: null };
        pauseBy('remote');
        return yes();
      case 'play':
        if (!P) return { ok: false, position_s: null };
        if (P.mini) expandPlayer({ navigate: false });
        // 1.26.14: "ok" only when the picture moves. It used to answer as soon as play() was asked.
        return (await playNow()) ? yes() : { ...no(), reason: 'stalled' };
      case 'seek':
        if (!P || P.live) return { ok: false, position_s: null };
        seekTo(c.position_s);
        return { ok: true, position_s: c.position_s };
      case 'stop': {
        if (!P) return { ok: true, position_s: null };
        const pos = at();
        if (!P.video.paused) pauseBy('stop');    // saves the position, as a pause does
        closePlayer();
        return { ok: true, position_s: pos };
      }
      case 'subtitles': {
        if (!P || P.live) return notPlaying();
        if (c.language === 'off') { await selectSubtitle(null); return yes(); }
        const file = currentFile();
        // 1.26.8 — "try other subtitles": the next result online not yet tried for this file, or back to
        // an earlier download ("previous", or "choose": the n-th downloaded in this language).
        if (c.search === 'next') {
          if (!file) return { ...no(), reason: 'no_file' };
          return fetchSubtitles(file, c.language, no, yes, true);
        }
        if (c.search === 'previous' || c.choose) {
          if (!file) return { ...no(), reason: 'no_file' };
          await rereadSubtitles(file);
          const dls = (file.subtitles || []).filter(x => x.downloaded && sameLang(x.lang || x.language, c.language))
            .sort((a, b) => (a.dl_id || 0) - (b.dl_id || 0));
          let at;
          if (c.choose) {
            at = c.choose - 1;
            if (!dls[at]) return { ...no(), reason: 'no_such' };
          } else {
            const cur = dls.findIndex(x => x.key === P.subtitleKey);
            at = cur === -1 ? dls.length - 1 : cur - 1;
            if (!dls.length) return { ...no(), reason: 'not_found' };
            if (at < 0) return { ...no(), reason: 'none_before' };
          }
          await selectSubtitle(dls[at].key);
          return { ...yes(), source: 'track', position: at + 1, of: dls.length };
        }
        const subs = (file?.subtitles || []).filter(x => sameLang(x.lang || x.language, c.language));
        const pick = subs.find(x => !x.forced && !x.image) || subs.find(x => !x.forced) || subs[0];
        if (pick) {
          await selectSubtitle(pick.key);
          return { ...yes(), ...(c.search ? { source: 'track' } : {}) };
        }
        if (c.search !== 'online') return { ...no(), reason: 'not_listed' };
        if (!file) return { ...no(), reason: 'no_file' };
        return fetchSubtitles(file, c.language, no, yes);
      }
      case 'audio': {
        if (!P || P.live) return notPlaying();
        const file = currentFile();
        const a = (file?.audio || []).find(x => sameLang(x.lang || x.language, c.language));
        if (!a) return { ...no(), reason: 'not_listed' };
        logNote('audio', a.language || a.lang || '');
        useAudio(a);                         // as the audio menu does
        keepAudio(a);
        await load(position(), { keepPaused: P.video.paused });
        return yes();
      }
      case 'next':
        if (photoStep(1)) return { ok: true, position_s: null };
        if (!P?.info?.next_id) return no();
        playNext();
        return { ok: true, position_s: null };
      case 'previous':
        return photoStep(-1) ? { ok: true, position_s: null } : no();
      case 'skip_intro': {
        const it = P?.intro;
        const t = P ? position() : 0;
        if (!it || t < it.start - 0.5 || t >= it.end - 1.5) return no();
        it.skipped = true;
        skippedIntro(t, it);
        return { ok: true, position_s: it.end };
      }
      case 'volume':
        if (!P) return no();
        P.video.volume = Math.max(0, Math.min(1, c.level));
        P.video.muted = c.level === 0;
        store.set('volume', P.video.volume); store.set('muted', P.video.muted ? '1' : '0');
        return yes();
      case 'mute':
        if (!P) return no();
        P.video.muted = !!c.muted;
        store.set('muted', P.video.muted ? '1' : '0');
        return yes();
      case 'minimize':
        if (!P || P.mini) return P ? yes() : no();
        minimizePlayer();
        return yes();
      case 'expand':
        if (!P) return no();
        if (P.mini) expandPlayer();
        return yes();
      case 'quality':
        if (!P || P.live) return notPlaying();
        if (!QUALITIES.some(([v]) => v === c.quality)) return { ...no(), reason: 'not_listed' };
        P.quality = c.quality; logNote('quality', c.quality); store.set('quality', c.quality);
        await load(position(), { keepPaused: P.video.paused });
        return yes();
    }
  } catch {
    // A play() the browser refused, a player gone mid-way. Until 1.26.12 this was a bare "failed", and on
    // the 2017 set it hid what was really going on: the switch had happened and something after it threw.
    return { ...no(), reason: 'error' };
  }
  return no();
}

export function minimizePlayer({ navigate = true } = {}) {
  if (!P || P.mini) return;
  closePanel();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  setAppFull(false);
  P.mini = true;
  const el = P.root.querySelector('.player');
  el.classList.add('mini');
  el.classList.remove('idle');
  clearTimeout(P.idleTimer);
  document.body.classList.add('mini-player');
  document.documentElement.classList.remove('player-open');   // browsing again: the page scrolls
  dockRefresh();
  keepMini();                                 // from here on, a refresh brings it back
  window.dispatchEvent(new CustomEvent('lenta:player-mini'));  // pages may play trailers again (muted)
  if (navigate) {                              // back to the page you came from (or Home)
    if (P.returnTo === 'back') history.back();
    else location.hash = P.returnTo || '#/';
  }
}

/** The title in the player: open its page (a show's page at this episode) and keep watching in the mini player. */
function openDetails() {
  if (!P) return;
  const id = P.itemId;
  minimizePlayer({ navigate: false });
  location.hash = `#/item/${id}`;          // an episode's page forwards to its show, opened at that episode
}

export function expandPlayer({ navigate = true } = {}) {
  if (!P || !P.mini) return;
  P.mini = false;
  forgetMini();              // full screen again: a refresh here is the router's business, not ours
  P.root.querySelector('.player').classList.remove('mini');
  document.body.classList.remove('mini-player');
  document.documentElement.classList.add('player-open');
  dockRefresh();
  window.dispatchEvent(new CustomEvent('lenta:playback'));     // full screen again: everything else is quiet
  P.returnTo = 'back';
  if (navigate && location.hash !== `#/play/${P.itemId}`) {
    P.expandNav = true;      // the router: this is the player opening out, not someone asking to play
    location.hash = `#/play/${P.itemId}`;   // the router sees it is open
  }
  if (appFs()) setAppFull(true);
  else if (isTouch() && !document.fullscreenElement && P.root.querySelector('.player').requestFullscreen) act('fullscreen');
  poke();
}

// The minimised video in the bar at the bottom (dock.js), the same bar as music and audiobooks.
const VIDEO = {
  id: 'video',
  visible: () => !!P?.mini,
  info: () => ({ title: P.info?.title || P.detail?.title || '', sub: P.info?.subtitle || '',
    href: P.live ? '#/livetv' : `#/item/${P.itemId}`, video: true, artLabel: 'Back to full screen' }),
  titleClick: (full) => {
    if (P.live) { if (!full) expandPlayer(); return; }
    if (full) openDetails(); else location.hash = `#/item/${P.itemId}`;
  },
  state() {
    const v = P.video;
    if (P.live?.canBack && P.info) {                                 // a bar like a film's, for the programme that is on (1.40.0)
      const at = liveAt(), now = Date.now() / 1000, on = airing(at);
      return { pos: at - on.start, dur: on.stop - on.start, buf: now - on.start, paused: v.paused, volume: v.volume, muted: v.muted, live: false,
               tv: { start: on.start, now, live: isNow() } };
    }
    const pos = position();
    let buf = pos;
    try {
      const b = v.buffered;
      for (let i = 0; i < b.length; i++) if (b.start(i) <= v.currentTime + 1 && b.end(i) > v.currentTime) buf = b.end(i) + (P.mode === 'direct' ? 0 : P.offset);
    } catch { /* nothing buffered */ }
    return { pos, dur: duration(), buf, paused: v.paused, volume: v.volume, muted: v.muted, live: !!P.live };
  },
  // Live has nowhere to skip to and nothing queued behind it, so those controls are left out.
  caps: () => (P.live?.canBack && P.info
    ? ({ back: 10, fwd: 30, prev: true, prevLabel: 'From the beginning', next: !isNow(), nextLabel: 'Next programme', settings: false, list: false })
    : P.live ? ({ live: true, settings: false, list: false, prev: false, next: false })
    : ({ back: 10, fwd: 30, prev: true, prevLabel: 'Back to the start', next: !!P.info?.next_id, nextLabel: 'Next episode',
        settings: true, settingsLabel: 'Playback settings', list: P.detail?.kind === 'episode', listLabel: 'Play queue',
        settingsOn: P.panel === 'settings', listOn: P.panel === 'queue' })),
  list(anchor, full) { if (!full) expandPlayer(); if (P.panel !== 'queue') openPanel('queue'); else closePanel(); },
  toggle: () => (P.video.paused ? playByHand() : pauseBy('you')),
  seek: (t) => (P.live ? P.live.canBack && seekLive(airing(liveAt()).start + t) : seekTo(t)),
  skip: (s) => skipBy(s),
  prev: () => (P.live ? fromStart() : seekTo(0)),
  next: () => (P.live ? nextProgramme() : playNext()),
  goLive: () => goLive(),
  stop: (full) => (full ? closePlayer() : closePlayer({ navigate: false })),
  artClick: () => expandPlayer(),
  more(anchor, full) {
    const big = () => { if (!full) expandPlayer(); };
    popMenu(anchor, [{ heading: P.info?.title || '' },
      full ? { label: 'Minimize player', action: () => minimizePlayer() } : { label: 'Full screen player', action: () => expandPlayer() },
      ...(P.live?.canBack ? [{ label: 'From the beginning', action: () => fromStart() }, ...(isNow() ? [] : [{ label: 'Back to live', action: () => goLive() }])] : []),
      ...(P.live ? [{ label: 'All channels', action: () => { location.hash = '#/livetv'; } }]
                 : [{ label: "Go to the title's page", action: () => openDetails() },
                    { label: 'Playback settings…', action: () => { big(); openPanel('settings'); } }]),
      ...(!P.live && P.detail?.kind === 'episode' ? [{ label: 'Play queue…', action: () => { big(); openPanel('queue'); } }] : []),
      ...(full ? [{ label: P.stats ? 'Hide playback info' : 'Playback info', action: () => act('stats') }] : []),
      { sep: true }, { label: 'Stop', action: () => (full ? closePlayer() : closePlayer({ navigate: false })) }]);
  },
  settings(anchor, full) { if (!full) expandPlayer(); if (P.panel !== 'settings') openPanel('settings'); else closePanel(); },
  thumb: (t, box) => showTrick(t, box),
  setVolume(v) {
    P.video.volume = v; P.video.muted = v === 0;
    store.set('volume', v); store.set('muted', P.video.muted ? '1' : '0');
  },
  setMuted(m) { P.video.muted = m; store.set('muted', m ? '1' : '0'); },
};
dockRegister(VIDEO, { priority: 2 });

// Android app: the picture-in-picture window was closed — the video stops, like in any video app
window.lentaPipClosed = () => { if (P && (!P.video.paused || P.pauseWho === 'hidden')) pauseBy('app'); };      // waiting for another app's silence ends too
// … and its own button, play or pause (app 1.3.1)
window.lentaPipToggle = () => { if (P) { if (P.video.paused) playByHand(); else pauseBy('you'); } };

// music or an audiobook starts: a minimised video makes way (one thing plays at a time)
window.addEventListener('lenta:music-start', () => { if (P?.mini) closePlayer({ navigate: false }); });

// The Back key of a television, sent by tv.js. The player has no Back button of its own: on a laptop
// you press Escape or leave full screen, and Stop lives in the … menu, which is no way out at all with
// a remote in your hand. Answering here keeps the knowledge of what Back should close — a settings
// panel first, the player itself after — with the player that owns both.
window.addEventListener('lenta:back', (e) => {
  if (!P) return;
  if (P.panel) { closePanel(); e.detail && (e.detail.did = 'closed the panel'); }
  else { closePlayer(); e.detail && (e.detail.did = 'left the player'); }
  e.preventDefault();                       // tells tv.js this was dealt with, rather than ignored
});

export function closePlayer({ navigate = true } = {}) {
  if (!P) return;
  const returnTo = P.returnTo;
  teardown('stopped');
  if (navigate) {
    if (returnTo === 'back') history.back();
    else location.hash = returnTo || '#/';
  }
}

// ---- Skip intro (intros found by the server: intros.py) ----------------------------------------------
async function loadSegments(fileId, tries = 0) {
  if (!P) return;
  P.intro = null;
  clearTimeout(P.segTimer);
  if ((state.prefs?.intro_skip || 'button') === 'off') return;
  let r = null;
  try { r = await api.get(`/api/files/${fileId}/segments`); } catch { return; }
  if (!P || P.fileId !== fileId) return;
  if (r.intro) P.intro = { ...r.intro, skipped: false, shown: false };
  else if (r.pending && tries < 10) P.segTimer = setTimeout(() => loadSegments(fileId, tries + 1), 60000);  // being analysed now
}

function skippedIntro(t, it) {
  logNote('intro', Math.max(0, Math.round(it.end - t)));
  seekTo(it.end);
}

function checkIntro() {
  const b = $('#pskip');
  const it = P?.intro;
  if (!b) return;
  if (!it || P.video.paused && !P.video.currentTime) { b.hidden = true; return; }
  const t = position();
  const inside = t >= it.start - 0.5 && t < it.end - 1.5;
  const mode = state.prefs?.intro_skip || 'button';
  if (inside && mode === 'auto' && !it.skipped && !P.dragging) {
    it.skipped = true;                                   // once per intro: "Watch intro" brings it back
    it.backTo = t;
    skippedIntro(t, it);
    showIntroButton(b, 'back');
    clearTimeout(it.hideTimer);
    it.hideTimer = setTimeout(() => { if (b.dataset.mode === 'back') b.hidden = true; }, 6000);
    return;
  }
  if (b.dataset.mode === 'back' && !b.hidden) return;
  if (inside && mode !== 'off') showIntroButton(b, 'skip');
  else b.hidden = true;
}

function showIntroButton(b, mode) {
  if (b.dataset.mode !== mode || b.hidden) {
    b.dataset.mode = mode;
    b.textContent = mode === 'back' ? 'Watch intro' : 'Skip intro';
    b.hidden = false;
  }
  if (!b.onclick) b.onclick = (e) => {
    e.stopPropagation();
    const it = P?.intro;
    if (!it) return;
    if (b.dataset.mode === 'back') { b.hidden = true; b.dataset.mode = ''; seekTo(Math.max(0, it.backTo ?? it.start)); }
    else { it.skipped = true; b.hidden = true; skippedIntro(position(), it); }
  };
}

// ---- seek-bar preview pictures (made by the server: trickplay.py) ----------------------------------
async function loadTrick(fileId, tries = 0) {
  if (!P) return;
  P.trick = null;
  clearTimeout(P.trickTimer);
  clearTimeout(P.segTimer);
  let t = null;
  try { t = await api.get(`/api/files/${fileId}/trickplay`); } catch { return; }
  if (!P || P.fileId !== fileId) return;
  if (t.ready) { P.trick = { ...t, fileId, loaded: new Set() }; return; }
  // not made yet: the server has just moved this video to the front of its queue; look again shortly
  if (tries < 20) P.trickTimer = setTimeout(() => loadTrick(fileId, tries + 1), 30000);
}

function showTrick(sec, box = $('#pthumb')) {
  const t = P?.trick;
  if (!box) return;
  if (!t) { box.hidden = true; return; }
  const per = t.cols * t.rows;
  const i = Math.max(0, Math.min(t.count - 1, Math.floor(sec / t.interval)));
  const sheet = Math.floor(i / per), n = i % per;
  const w = box.classList.contains('dk-thumb') ? (box.closest('.dock-full') ? 240 : 192) : Math.min(240, Math.round(window.innerWidth * 0.36)), k = w / t.width, h = Math.round(t.height * k);
  const url = `/api/files/${t.fileId}/trickplay/${sheet}.jpg`;
  if (!t.loaded.has(sheet)) {                      // fetch the sheet (and the next one) once
    t.loaded.add(sheet);
    new Image().src = url;
    if (sheet + 1 < t.sheets && !t.loaded.has(sheet + 1)) { t.loaded.add(sheet + 1); new Image().src = `/api/files/${t.fileId}/trickplay/${sheet + 1}.jpg`; }
  }
  box.hidden = false;
  box.style.width = `${w}px`;
  box.style.height = `${h}px`;
  box.style.backgroundImage = `url("${url}")`;
  box.style.backgroundSize = `${t.cols * w}px ${t.rows * h}px`;
  box.style.backgroundPosition = `-${(n % t.cols) * w}px -${Math.floor(n / t.cols) * h}px`;
}

// Android app: keep the screen on while a video plays
// The Android app has its own full screen (sideways, bars hidden): it needs no tap first, unlike the page's own
// full-screen request, and menus show over the video as on any page.
const appFs = () => typeof window.LentaApp?.fullscreen === 'function';
function setAppFull(on) {
  if (!P || !appFs() || !!P.appFull === on) return;
  P.appFull = on;
  document.documentElement.classList.toggle('app-full', on);
  try { window.LentaApp.fullscreen(on); } catch { /* an older app */ }
  onFs();
}
const isFull = () => !!document.fullscreenElement || !!P?.appFull;

function keepAwake(on) { try { window.LentaApp?.keepScreenOn(on); } catch { /* not in the app */ } }

function teardown(reason, { quiet = false } = {}) {
  if (!P) return;
  logClose();
  forgetMini();
  dockUnmount(P.dock);
  keepAwake(false);
  report(reason);
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  setAppFull(false);
  cancelAnimationFrame(P.raf);
  clearTimeout(P.idleTimer);
  clearInterval(P.statsTimer);
  clearTimeout(P.trickTimer);
  if (P.hls) P.hls.destroy();
  // The television keeps showing the last frame unless its player is stopped, so this is not optional.
  if (P.tvPlayer) { P.tvPlayer.destroy(); P.tvPlayer = null; }
  if (P.sessionId) fetch(`/api/hls/${P.sessionId}`, { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
  // Say we have gone, so the tuner can be reclaimed rather than waiting for the viewer to time out.
  if (P.live?.feedId) fetch(`/api/livetv/live/${P.live.feedId}?token=${encodeURIComponent(P.live.token)}`,
    { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
  clearInterval(P.live?.keepalive);
  clearTimeout(P.live?.letGo);
  clearTimeout(P.skipTimer);
  restoreOverlays();
  P.video.removeAttribute('src');
  P.video.load();
  document.removeEventListener('keydown', onKey, true);
  document.removeEventListener('fullscreenchange', onFs);
  P.root.innerHTML = '';
  document.body.classList.remove('mini-player');
  document.documentElement.classList.remove('player-open');
  P = null;
  dockRefresh();
  if (!quiet) window.dispatchEvent(new CustomEvent('lenta:playback-ended'));
}

/** What is on, in the bar under the picture, and what follows (1.36.3). Asked for once for the hours ahead and looked up
 *  in that from then on, so the words change when the programme does and the server is not asked every time. */
async function whatsOn(p) {
  const { live } = p;
  let now = Date.now() / 1000;
  if (!live.guide || now > live.guide.until) {
    live.guide = { until: now + 300, programmes: live.guide?.programmes || [] };          // while it is on its way, and if it fails
    try {
      const ask = (from, hours) => api.get(`/api/livetv/epg?channel=${live.channelId}&start=${Math.round(from)}&hours=${hours}`).then((d) => d.channels[0]?.programmes || []);
      const [got, was] = await Promise.all([ask(now, 6), live.canBack ? ask(now - live.canBack * 3600, live.canBack).catch(() => []) : []]);
      live.guide = { until: got.length ? now + 3 * 3600 : now + 300, programmes: [...was.filter((x) => !got.some((y) => y.start === x.start)), ...got] };
    } catch { /* a guide is a nicety: the channel plays without it */ }
  }
  if (P !== p || !p.info || !live.channel) return;
  if (live.canBack) now = liveAt();                        // what is on the screen, which may be this morning's
  const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const on = live.guide.programmes.find((x) => x.start <= now && x.stop > now);
  const next = live.guide.programmes.find((x) => x.start > now);
  const said = [live.channel.number ? `Channel ${live.channel.number}` : 'Live TV', on && `${on.title} (${clock(on.start)} – ${clock(on.stop)})`,
                next && `Next: ${next.title}${on ? '' : ` at ${clock(next.start)}`}`].filter(Boolean).join('  ·  ');
  if (said === p.info.subtitle) return;
  p.info.subtitle = said;
  dockUpdate();
}

const SCREEN = Math.random().toString(36).slice(2, 12);      // this page, to the server: one page shows one channel

/** The end of a live channel, in words that say whose fault it is: `picture` when it is still coming in and this screen
 *  cannot show it. Until 1.36.2 the provider was blamed for that too. */
function liveStopped(picture = false) {
  P.hls?.stopLoad();
  if (P.live) P.live.failed = picture ? 'picture_refused' : 'not_started';
  if (picture) {
    return showMessage("This screen can't show this channel", 'The channel is coming in, but its picture cannot be shown here, even converted. Settings › Live TV › Playing now has the details.', true);
  }
  showMessage('The channel stopped', P.live?.detail?.input === 'internet' ? 'The provider stopped sending this channel, and asking again did not bring it back.'
    : 'The tuner stopped sending this channel. It may have been taken for a scan, or the signal dropped.', true);
}

/** A picture the decoder cannot swallow — a signal that broke off in the middle of one — ends the video element
 *  for good, and hls.js says nothing about it: the channel stood there, paused, while LENTA went on receiving it
 *  (1.36.0). Give the element a fresh start past the broken part, a step further each time, and play. The third
 *  time within a minute it is not one bad moment but the picture itself: have the server convert it (1.36.2). */
function mendLive(why = '', hopeless = false) {
  const { live, video, hls } = P;
  const mine = P;
  if (live.converting) return true;
  const now = Date.now();
  live.mends = (live.mends || []).filter((t) => now - t < 60000);
  live.mends.push(now);
  console.warn('[LENTA player] live picture:', why || 'refused', live.mends.length);
  if (live.mends.length > 5) { liveStopped(true); return true; }
  if (live.feedId && !live.converted && (hopeless || live.mends.length >= 3)) {
    live.converting = true;
    showSpinner(true);
    if (hls) { hls.destroy(); P.hls = null; }
    api.post(`/api/livetv/live/${live.feedId}/unplayable?token=${encodeURIComponent(live.token)}`, { why: String(why || 'the picture was refused').slice(0, 300) })
      .catch(() => ({ converted: false }))
      .then((r) => {
        live.converting = false;
        if (P !== mine) return;
        live.converted = true;
        if (!r.converted) { liveStopped(true); return; }
        live.mends = [];
        reopen();
      });
    return true;
  }
  if (!hls) {                                                           // the television's own player: ask for the channel again
    setTimeout(() => { if (P === mine) reopen(); }, 1000);
    return true;
  }
  const at = Math.max(live.back ? 0 : hls.liveSyncPosition || 0, video.currentTime + 2 * live.mends.length);
  video.addEventListener('loadedmetadata', () => { video.currentTime = at; }, { once: true });     // hls.js itself would go back to where it broke
  hls.recoverMediaError();
  if (!P.pauseWho) video.play().catch(() => {});
  return true;
}

// ---------------------------------------------------------------- loading streams
// Counted across all players, never per player: a channel opened twice in a row is two players, and both began at 1. The answer
// to the first was then taken for the second's, and the first went on as a viewer nobody was, with a place at the provider (1.40.1).
let lives = 0;
async function loadLive(at = null) {
  const { channelId } = P.live, seq = P.live.seq = ++lives, was = P.live.channel;
  P.live.failed = '';
  P.live.letGone = false;
  clearTimeout(P.live.letGo);
  if (at) {
    P.live.going = at;
    if (P.hls) P.hls.stopLoad();                    // the picture stands until the other one is there
    P.inLoad = true;
    P.video.pause();
  }
  logExpect();
  showSpinner(true);
  if (!playsHlsItself(P.video)) ensureHls().catch(() => {});         // the library while the channel starts, not after it (1.39.0)
  let r;
  try {
    r = await api.post(`/api/livetv/channels/${channelId}/watch`, { screen: SCREEN, ...(at ? { at: Math.round(at) } : {}) });
  } catch (err) {
    if (P?.live?.seq !== seq || P.live.channelId !== channelId) return;
    P.inLoad = false;
    P.live.going = null;
    if (at && was) {                                // it was on, and what was asked for is not to be had: on with it as it is
      toast(err.reason === 'seats_full' ? err.message : String(err.message).split('  —  ')[0], 'error');
      P.pauseWho = null;
      return loadLive();
    }
    // The server says why in words — every input busy, a scan running, no lock — so show that.
    if (P?.live?.channelId === channelId) P.live.failed = err.reason || 'not_started';
    return showMessage('This channel will not start', err.message);
  }
  if (!P || P.live?.channelId !== channelId || P.live.seq !== seq) {          // closed, or flipped on, while we waited
    fetch(`/api/livetv/live/${r.id}?token=${encodeURIComponent(r.token)}`,
      { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
    return;
  }
  P.live.feedId = r.id;
  P.live.token = r.token;
  P.live.channel = r.channel;
  P.live.detail = r.info;
  P.live.canBack = r.channel.back || 0;
  P.live.back = r.from ? { at: r.from } : null;
  if (r.from && /\?at=/.test(location.hash)) history.replaceState(history.state, '', location.hash.split('?')[0]);      // a page loaded again starts with now
  P.live.going = null;
  P.live.pausedAt = null;
  $$('.player [data-a="back10"], .player [data-a="fwd10"]').forEach((b) => { b.hidden = !P.live.canBack; });
  P.info = { title: r.channel.name, subtitle: r.channel.number ? `Channel ${r.channel.number}` : 'Live TV',
             duration: 0, mode: r.info?.mode || 'live' };
  P.mode = 'live';
  logSent({ mode: r.info?.mode });
  P.offset = 0;
  dockUpdate();
  whatsOn(P);
  // Tell the server we are still here; without it the tuner is handed back after a minute or so.
  clearInterval(P.live.keepalive);
  P.live.keepalive = setInterval(() => {
    if (P?.live) whatsOn(P);
    if (P?.live?.feedId) api.get(`/api/livetv/live/${P.live.feedId}/index.m3u8?token=${encodeURIComponent(P.live.token)}`)
      .catch(() => {});
  }, 15000);

  const url = `${r.url}?token=${encodeURIComponent(r.token)}`;
  const video = P.video;
  if (P.hls) { P.hls.destroy(); P.hls = null; }
  if (!playsHlsItself(video)) await ensureHls();
  if (!P?.live || P.live.feedId !== r.id) return;           // closed while the library was being fetched
  if (playsHlsItself(video)) {
    video.src = P.live.back ? `${url}&step=1` : url;
    // hls.js is slower here but it does work, and a stuttering channel beats a black screen.
    watchNative(video, () => !!P?.live && !P.hls && P.live.feedId === r.id, reopen);
  } else if (window.Hls && window.Hls.isSupported()) {
    const hls = new window.Hls({
      lowLatencyMode: false,
      // Broadcast television is not a low-latency problem: a few seconds behind the live edge costs
      // nothing and is the difference between steady playback and constant rebuffering.
      ...(P.live.back ? { startPosition: 0, liveSyncDurationCount: 3 } : { liveSyncDurationCount: 4, liveMaxLatencyDurationCount: 20 }),
      liveDurationInfinity: true,
      maxBufferLength: 30, maxMaxBufferLength: 60, backBufferLength: 30,
      maxBufferHole: 1,
      manifestLoadPolicy: policy(30000, 4), playlistLoadPolicy: policy(20000, 6), fragLoadPolicy: policy(30000, 6),
      xhrSetup: (xhr) => { xhr.withCredentials = true; },
    });
    P.hls = hls;
    // A buffer stall on live means we have drifted to the edge and run out: jump back to where the
    // stream actually is rather than waiting for segments that are still being written.
    const toLiveEdge = () => {
      if (P.live.back) return;               // the past has no such edge: it waits where it is
      try {
        const s = video.seekable;
        if (s.length) video.currentTime = Math.max(0, s.end(s.length - 1) - 6);
        video.play().catch(() => {});
      } catch { /* nothing seekable yet */ }
    };
    hls.on(window.Hls.Events.ERROR, (_, data) => {
      if (!P) return;
      if (!data.fatal) {
        if (data.details === 'bufferStalledError' && (P.live.stalls = (P.live.stalls || 0) + 1) % 3 === 0) toLiveEdge();
        return;
      }
      // A live stream drops segments as it goes; recovering is normal, giving up is not.
      if (data.type === window.Hls.ErrorTypes.NETWORK_ERROR && (P.live.retries = (P.live.retries || 0) + 1) <= 8) {
        setTimeout(() => { if (P?.hls === hls) { hls.startLoad(); toLiveEdge(); } }, 1000);
        return;
      }
      if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR
          && mendLive(`${data.details} ${data.error?.message || ''}`, /AddCodec|IncompatibleCodecs/.test(data.details))) return;
      liveStopped();
    });
    hls.on(window.Hls.Events.FRAG_BUFFERED, () => { if (P?.hls === hls) P.live.retries = 0; });   // it works again: forgiven
    hls.loadSource(url);
    hls.attachMedia(video);
  } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
    video.src = P.live.back ? `${url}&step=1` : url;                       // Safari plays HLS itself
  } else {
    P.live.failed = 'picture_refused';
    return showMessage("This browser can't play live TV", 'LENTA needs a browser with HLS support.');
  }
  showSpinner(false);
  P.inLoad = false;
  video.play().catch(() => {});
  keepAwake(true);
}

// ---- watching back (1.40.0) ------------------------------------------------------------------------------
// A channel the provider keeps can be gone back in. What is on the screen has a time of day, and that is where it "is":
// `live.back` is set while it comes from the past, with the time its stream begins at. Everything the present does stays as
// it was; the past is another stream of the same channel, asked for by the time it is to begin.
const FRESH = 30;                // seconds: nearer to now than this the provider may not have it yet
const EDGE = 20;                 // and going forward to here is going back to live
const LET_GO = 60000;            // paused this long, the provider's place is given back

/** How far behind the present the picture is while it is live: what the player has in hand. */
function liveLag() {
  const v = P.video, s = v.seekable;
  try { const d = s.length ? s.end(s.length - 1) - v.currentTime : 4; return d >= 0 && d < 60 ? d : 4; } catch { return 4; }
}

/** The time of day of what is on the screen, or of where it is going. */
function liveAt() {
  const { live } = P;
  if (live.going) return live.going;
  if (live.back) return live.back.at + (P.video.currentTime || 0);
  return live.pausedAt || Date.now() / 1000 - liveLag();
}
const isNow = () => !P.live.back && !P.live.going && !(P.live.pausedAt && Date.now() / 1000 - P.live.pausedAt > EDGE);

/** The programme at this moment. Where the guide knows nothing, the hour of the clock. */
function airing(t) {
  const on = (P.live.guide?.programmes || []).find((x) => x.start <= t && x.stop > t);
  const h = Math.floor(t / 3600) * 3600;
  return on && on.stop - on.start < 6 * 3600 ? on : { start: h, stop: h + 3600 };
}

const reopen = () => { if (P?.live) loadLive(P.live.back ? liveAt() : null); };

function goLive() {
  if (!P?.live?.canBack) return;
  clearTimeout(P.skipTimer);
  P.skipTimer = 0;
  P.pauseWho = null;
  if (!P.live.back && !P.live.going && !P.live.pausedAt) return;
  logExpect();
  P.live.going = null; P.live.pausedAt = null;
  loadLive();
  dockUpdate();
}

function seekLive(t, { gather = false } = {}) {
  const { live, video } = P, now = Date.now() / 1000;
  if (!live.canBack || !P.info) return;
  t = Math.max(now - live.canBack * 3600 + 120, t);
  if (live.back || live.going || live.pausedAt) {
    if (t >= now - EDGE) { goLive(); return; }
  } else {
    if (t > liveAt() && liveLag() < 6) return;           // there is nothing beyond now
    t = Math.min(t, now - 4);
  }
  logExpect(liveAt(), t);
  clearTimeout(P.skipTimer);
  P.skipTimer = 0;
  const s = video.seekable, there = video.currentTime + t - liveAt();
  if (!live.going && !live.letGone && s.length && there >= s.start(0) + 1 && there <= s.end(s.length - 1) - 2 && (live.back || (!live.pausedAt && now - t < 18))) {
    video.currentTime = there;                          // it is in hand already
    whatsOn(P);
    return;
  }
  live.going = Math.min(t, now - FRESH);
  whatsOn(P);
  const mine = P, go = () => { if (P === mine) { P.skipTimer = 0; P.pauseWho = null; loadLive(live.going); } };
  if (gather) { showSpinner(true); P.skipTimer = setTimeout(go, 350); } else go();
  dockUpdate();
}

/** From the beginning of what is on; pressed again there, the programme before it. */
function fromStart() {
  if (!P?.live?.canBack) return;
  const at = liveAt(), on = airing(at);
  seekLive(at - on.start < 12 ? airing(on.start - 1).start : on.start);
}
function nextProgramme() { if (P?.live?.canBack) seekLive(airing(liveAt()).stop); }

/** A pause on such a channel lasts as long as it lasts: after a while the provider is let go, and it goes on from there. */
function pausedLive() {
  const { live } = P;
  if (!live?.canBack || live.going) return;
  const at = liveAt(), mine = P;
  if (!live.back) live.pausedAt = at;
  clearTimeout(live.letGo);
  live.letGo = setTimeout(() => {
    if (P !== mine || !P.video.paused || live.going || !live.feedId) return;
    if (live.back) live.pausedAt = at;
    live.letGone = true;
    clearInterval(live.keepalive);
    if (P.hls) P.hls.stopLoad();
    fetch(`/api/livetv/live/${live.feedId}?token=${encodeURIComponent(live.token)}`, { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
    live.feedId = null;
  }, LET_GO);
}

/** Play, after a pause on such a channel. True when it has to be asked for again; a short one goes on by itself. */
function goOnFromPause() {
  const { live } = P;
  if (!live?.canBack || live.going) return false;
  clearTimeout(live.letGo);
  const at = live.pausedAt;
  if (!live.letGone && (live.back || !at || Date.now() / 1000 - at < 14)) { live.pausedAt = null; return false; }
  live.going = Math.min(at - 2, Date.now() / 1000 - FRESH);
  loadLive(live.going);
  dockUpdate();
  return true;
}

/** Back to live, or to a moment, on the channel that is already open: from the guide. */
export function liveTo(at) {
  if (!P?.live) return;
  if (at) seekLive(at); else goLive();
}


// Numbered across every player this page opens, not per player. A per-player count starts again at 1
// for each film, so the answer to film A's start could arrive after film B had been opened, find B's
// count also at 1, and put A's stream into B's player — with B's own conversion left running on the
// server for nobody (1.24.0: a voice assistant switching films by address found it).
let loads = 0;

// ---- a long pause (1.28.1) -------------------------------------------------------------------------------
// Paused, the player stops asking for video once its buffer is full, and the server stops a conversion
// nobody has asked anything of for IDLE_TIMEOUT (90 s, transcode.py) — which is right: it frees the card.
// But on resume the buffer played out and the next piece was asked of a conversion that no longer
// existed, and "The stream stopped" covered the picture (Vlad, 30 Nov). So: after a pause of any length
// worth asking about, ask whether the conversion is still there, and if not, build the stream again from
// the second it stood at — before the buffer runs out, not after. A direct play has no conversion.
const STALE_PAUSE = 20000;
async function afterLongPause(mine) {
  const sid = mine.sessionId;
  if (!sid || mine.mode === 'direct' || mine.live) return;
  let gone = false;
  try {
    const r = await fetch(`/api/hls/${sid}/index.m3u8`, { credentials: 'same-origin', cache: 'no-store' });
    gone = r.status === 404;           // asking also tells a living conversion someone is here again
  } catch { return; }                  // the network, not the conversion: hls.js deals with that
  if (!gone || P !== mine || mine.sessionId !== sid) return;
  tvNote('play', 'the conversion ended during the pause — building it again from here');
  load(position());
}
// The net under it, for any other way a conversion goes away while watched: a stream that fails on the
// network is rebuilt from where it stood, twice a minute at most, before the message is shown.
const REBUILDS = 2, REBUILD_WINDOW = 60000;
function rebuildStream() {
  if (!P || P.live || P.mode === 'direct') return false;
  const now = Date.now();
  P.rebuilds = (P.rebuilds || []).filter(t => now - t < REBUILD_WINDOW);
  if (P.rebuilds.length >= REBUILDS) return false;
  P.rebuilds.push(now);
  tvNote('play', 'the stream broke — building it again from here');
  load(position(), { keepPaused: P.video.paused && !!P.pauseWho });
  return true;
}

/** The film was handed over with its picture untouched and the screen cannot show it: have it converted (1.38.5).
 *
 *  Until then the answer to "nothing came up" was to build the very same stream again, which failed the very same way.
 *  Said once per film: after that every start and every jump in it is a converted one.
 */
function convertInstead(why, at = position()) {
  if (!P || P.live || P.mode !== 'remux' || P.convert) return false;
  P.convert = true;
  console.warn(`[LENTA player] ${why}: asking for this film to be converted`);
  tvNote('play', `${why} — asking for the film to be converted`);
  load(at, { keepPaused: P.video.paused && !!P.pauseWho });
  return true;
}
// Looked at from the first second: video has arrived for the moment asked for, the film is not paused, and still not one
// picture moves. A decoder that will not start says nothing, so somebody has to watch it.
const STUCK_LOOKS = 7, STUCK_EVERY = 500;
function watchPicture(video, seq, asked) {
  let stuck = 0;
  const timer = setInterval(() => {
    if (!P || seq !== P.loadSeq || P.mode !== 'remux' || P.pauseWho) return clearInterval(timer);
    if (P.shownOnce) return clearInterval(timer);
    let ahead = 0;
    for (let i = 0; i < video.buffered.length; i++) ahead = Math.max(ahead, video.buffered.end(i) - Math.max(video.currentTime, video.buffered.start(i)));
    stuck = ahead <= 2 || video.paused ? 0 : stuck + (video.seeking ? 0.5 : 1);      // on its way to the place: twice as long
    if (stuck < STUCK_LOOKS) return;
    clearInterval(timer);
    convertInstead('the picture never came', asked);
  }, STUCK_EVERY);
}

async function load(position, { keepPaused = false } = {}) {
  if (P) P.inLoad = true;       // a stream being rebuilt pauses the element; that is not a pause (1.26.14)
  try { return await loadInner(position, { keepPaused }); } finally { if (P) setTimeout(() => { if (P) P.inLoad = false; }, 500); }
}

async function loadInner(position, { keepPaused = false } = {}) {
  const seq = P.loadSeq = ++loads;
  logExpect();
  clearTimeout(P.skipTimer);
  P.skipTimer = 0;
  P.wanted = position;
  P.wantedAt = Date.now();
  P.landed = null;
  showSpinner(true);
  let info;
  try {
    info = await api.post('/api/playback', {
      item_id: P.itemId, file_id: P.fileId, quality: P.quality, start: position,
      audio_index: P.audioIndex, subtitle_key: P.burnedKey, caps: capabilities(P.forceHls),
      replace_session: P.sessionId, convert: !!P.convert,
    });
  } catch (err) {
    if (!P || seq !== P.loadSeq) return;            // a film nobody is waiting for any more
    return showMessage("Playback didn't start", err.message, true);
  }
  if (!P || seq !== P.loadSeq) {
    // Superseded while the server was starting it: nobody will ever ask for this stream, so say so
    // now rather than leaving a conversion running until the server notices it is idle.
    if (info?.session_id && info.session_id !== P?.sessionId) {
      fetch(`/api/hls/${info.session_id}`, { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
    }
    return;
  }
  P.info = info;
  logSent(info, info.quality || P.quality);
  P.sessionId = info.session_id;
  P.offset = info.offset || 0;
  P.mode = info.mode;
  dockUpdate();
  const video = P.video;
  if (P.hls) { P.hls.destroy(); P.hls = null; }
  P.shownOnce = false; P.shownFrom = null;      // from here on it is the new stream that is looked at
  if (info.mode !== 'direct' && !playsHlsItself(video)) {
    await ensureHls();
    if (!P || seq !== P.loadSeq) return;                    // closed while the library was being fetched
  }
  if (info.mode === 'direct') {
    video.src = info.url;
    video.addEventListener('loadedmetadata', () => { if (position > 0) video.currentTime = position; }, { once: true });
  } else if (playsHlsItself(video)) {
    video.src = info.url;
    if (info.lead > 0) video.addEventListener('loadedmetadata', () => { video.currentTime = info.lead; }, { once: true });
    watchNative(video, () => !!P && seq === P.loadSeq && !P.hls, () => load(position, { keepPaused }));
  } else if (window.Hls && window.Hls.isSupported()) {
    // The stream begins on the keyframe before the wanted position (info.offset); start playing
    // info.lead seconds into it so playback, the seek bar and subtitles all match the film.
    const hls = new window.Hls({
      startPosition: info.lead || 0,
      maxBufferLength: 40, maxMaxBufferLength: 120, backBufferLength: 90,
      manifestLoadPolicy: policy(60000, 3), playlistLoadPolicy: policy(30000, 4), fragLoadPolicy: policy(60000, 8),
      xhrSetup: (xhr) => { xhr.withCredentials = true; },
    });
    P.hls = hls;
    // The stream carries the film's own timestamps: read where it really starts and correct the clock
    // used by the seek bar and subtitles (the server's figure is the keyframe it expects FFmpeg to land on).
    hls.on(window.Hls.Events.INIT_PTS_FOUND, (_, data) => {
      if (!P || P.hls !== hls || data.id !== 'main' || !data.timescale) return;
      const actual = data.initPTS / data.timescale - (info.origin || 0);
      if (!Number.isFinite(actual) || Math.abs(actual - P.offset) > 60) return;   // implausible: keep the estimate
      const wanted = P.offset + (info.lead || 0);
      if (Math.abs(actual - P.offset) > 0.04) {
        P.offset = actual;
        lastSubText = null;
        // Still at the start of this stream: move to the exact moment that was asked for.
        if (video.currentTime < (info.lead || 0) + 2) video.currentTime = Math.max(0, wanted - actual);
      }
    });
    hls.on(window.Hls.Events.ERROR, (_, data) => {
      // 1.32.3: say what went wrong. Until now a stream that stopped left nothing anywhere — FFmpeg's log was
      // clean and the console empty (The Terminator at 1:05:40, 11 Dec) — so the reason could not be found.
      if (data && (data.fatal || data.type === window.Hls.ErrorTypes.NETWORK_ERROR)) {
        const why = streamError(data);
        console.warn(`[LENTA player] ${data.fatal ? 'fatal' : 'retrying'}: ${why}`);
        tvNote('play', `stream ${data.fatal ? 'failed' : 'hiccup'}: ${why}`);
        if (data.fatal && P) P.lastStreamError = why;
      }
      if (!data.fatal || !P) return;
      // Nothing has been shown yet: starting the same bytes again cannot help (1.38.5). Later on, one hiccup is only that.
      if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR && !P.shownOnce && convertInstead(`the stream could not be read (${data.details})`, position)) return;
      if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR && data.details !== 'bufferAddCodecError' && (P.recoveries = (P.recoveries || 0) + 1) <= (P.mode === 'remux' ? 1 : 2)) {
        hls.recoverMediaError();
        return;
      }
      hls.stopLoad();
      if (data.type === window.Hls.ErrorTypes.MEDIA_ERROR && convertInstead(`the stream could not be read (${data.details})`)) return;
      if (data.type === window.Hls.ErrorTypes.NETWORK_ERROR && rebuildStream()) return;   // 1.28.1
      if (data.details === 'bufferAddCodecError' || data.details === 'manifestIncompatibleCodecsError') {
        showMessage("This browser can't decode the stream", 'LENTA streams H.264 video with AAC audio. Use a current Chrome, Edge, Firefox or Safari.');
        return;
      }
      showMessage('The stream stopped', `The player could not go on with this stream (${P.lastStreamError || data.details}).`
        + ' If it happens again at the same point, note what it says here.', true);
    });
    hls.loadSource(info.url);
    hls.attachMedia(video);
  } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
    video.src = info.url;  // Safari plays HLS natively
    if (info.lead > 0) video.addEventListener('loadedmetadata', () => { video.currentTime = info.lead; }, { once: true });
  } else {
    return showMessage('This browser cannot play streams', 'Use a current version of Chrome, Edge, Firefox or Safari.');
  }
  if (P.speed) { video.defaultPlaybackRate = P.speed; video.playbackRate = P.speed; }
  // askPlay, not play().catch: an engine that answers play() with nothing stopped everything after this line, and
  // with it the look at whether the film really got going (1.35.0).
  if (!keepPaused) askPlay(video);
  if (P.stats) renderStats();
  watchStart(video, seq, position);
  if (P.hls && P.mode === 'remux') watchPicture(video, seq, position);
}

/** Say, in the key watcher, how this film was handed to the screen and whether it ever arrived.
 *
 *  Which of the four routes above a given television takes is not something that can be worked out from
 *  anywhere but that television, and a set that shows a black rectangle looks the same whichever one
 *  failed. Written only when the watcher is on, so it costs nothing the rest of the time.
 */
function watchStart(video, seq, asked) {
  const route = P.mode === 'direct' ? 'the file itself'
    : P.hls ? 'hls.js' : playsHlsItself(video) ? 'the set plays the playlist itself' : 'the playlist, natively';
  tvNote('play', `${P.mode} via ${route}; asked for ${Math.round(asked)}s, stream starts at ${Math.round(P.offset)}s`);
  clearTimeout(P.startTimer);
  const look = (secs) => setTimeout(() => {
    if (!P || seq !== P.loadSeq) return;
    const v = P.video;
    // 1.26.14: someone paused it — that is a choice, not a stall. Until now a pause in the first twenty
    // seconds read as "nothing arrived", and the stream was rebuilt and started over the pause.
    if (P.pauseWho) return;
    const err = v.error ? ` error ${v.error.code} ${v.error.message || ''}` : '';
    if (v.readyState >= 2 && v.currentTime > 0 && !v.paused) {
      tvNote('play', `playing after ${secs}s, at ${Math.round(position())}s of the film`);
      return;
    }
    tvNote('play', `${secs}s later: still nothing — readyState ${v.readyState}, at ${Math.round(v.currentTime)}s,`
      + ` ${v.paused ? 'paused' : 'running'}${err}`);
    if (secs < 20) { P.startTimer = look(20); return; }
    // Twenty seconds of a direct play with no frame. Until 1.18.0 this only wrote the line above and
    // gave up, which is why a film that would not start stayed not started: a television that cannot
    // manage a stream does not report an error, it simply stalls, so the error handler — which does
    // know how to recover — never runs. Do what it would have done. The server repackages the file and
    // the film starts, a few seconds late rather than never.
    if (P.mode === 'direct' && !P.forceHls) {
      tvNote('play', 'nothing arrived: asking the server to repackage it');
      P.forceHls = true;
      load(position(), { keepPaused: !!P.pauseWho });
    }
  }, secs * 1000);
  P.startTimer = look(6);
}

// One line naming what hls.js gave up on: its own words, the HTTP status, which piece and how long it took.
function streamError(d) {
  const parts = [d.details || d.type || 'error'];
  const code = d.response?.code ?? d.networkDetails?.status;
  if (code !== undefined && code !== null) parts.push(`HTTP ${code}`);
  const f = d.frag;
  if (f && f.sn !== undefined) parts.push(`piece ${f.sn}`);
  const st = d.stats || f?.stats;
  if (st?.loading?.start && st?.loading?.end) parts.push(`${Math.round(st.loading.end - st.loading.start)} ms`);
  if (d.error?.message) parts.push(d.error.message);
  return parts.join(', ');
}

function policy(ttfb, retries) {
  return { default: { maxTimeToFirstByteMs: ttfb, maxLoadTimeMs: ttfb * 2,
    timeoutRetry: { maxNumRetry: 2, retryDelayMs: 0, maxRetryDelayMs: 0 },
    errorRetry: { maxNumRetry: retries, retryDelayMs: 1000, maxRetryDelayMs: 8000 } } };
}

// Where the film is; while it is on its way somewhere else, where it is going (1.35.0). A converted film takes
// seconds to get there, and until then this used to answer with where it had been: so four presses of ▶ asked
// for ten seconds further four times over, and anything that rebuilt the stream meanwhile went back.
const shownAt = () => (P.mode === 'direct' ? 0 : P.offset) + (P.video.currentTime || 0);
const position = () => { settleWanted(); return P.wanted != null ? P.wanted : shownAt(); };
const duration = () => (P.live ? 0 : P.info?.duration || P.video.duration || 0);

// ◀ ▶ and the ±10 s buttons: presses that come together add up, and the server is asked once, for where they end.
function skipBy(secs) {
  if (P?.live?.canBack) { seekLive(liveAt() + secs, { gather: true }); return; }
  if (!P?.info || P.live) return;
  seekTo(position() + secs, { gather: true });
}

function seekTo(t, { gather = false } = {}) {
  if (!P?.info || P.live) return;      // live is where it is; there is nothing either side of now
  t = Math.max(0, Math.min(t, duration() - 1));
  logExpect(position(), t);
  clearTimeout(P.skipTimer);
  P.skipTimer = 0;
  if (P.mode === 'direct' && P.wanted == null) { P.video.currentTime = t; return; }
  const rel = t - P.offset;
  const s = P.video.seekable;
  const end = s.length ? s.end(s.length - 1) : 0;
  if (rel >= 0 && rel <= end - 2 && !P.inLoad) { P.wanted = null; P.video.currentTime = rel; return; }
  // Outside what the server has made: a new stream from there.
  const mine = P;
  const go = () => { if (P === mine) { P.skipTimer = 0; load(t, { keepPaused: mine.keepPaused }); } };
  if (P.wanted == null) P.keepPaused = P.video.paused;       // before a stream being rebuilt pauses the picture itself
  P.wanted = t;
  P.wantedAt = Date.now();
  // The wait is set before anything asks where the film is: the old picture is still showing, and would be believed.
  if (gather) { showSpinner(true); P.skipTimer = setTimeout(go, 350); } else go();
  dockUpdate();
}

// The new stream is showing its picture: from here on the picture says where the film is. A stream that landed
// somewhere else is believed as soon as it is seen to run.
function settleWanted() {
  if (P.wanted == null || P.skipTimer || P.inLoad) return;
  const v = P.video, at = v.currentTime || 0;
  if (v.readyState < 2 || v.seeking) return;
  if (P.landed == null) P.landed = at;
  const off = shownAt() - P.wanted;
  if ((off > -2 && off < 12) || at > P.landed + 1.5 || Date.now() - P.wantedAt > 20000) { P.wanted = null; P.landed = null; }
}

// ---------------------------------------------------------------- UI state
function showSpinner(on) {
  const c = $('#pc');
  if (!c) return;
  if (on) mount(c, html`<div class="spinner"></div>`);
  else if (c.querySelector('.spinner')) c.innerHTML = '';
}

const FAILS = { "This browser can't decode the stream": 'cannot_decode', "This video can't play": 'cannot_decode', 'The stream stopped': 'stream_stopped', 'No playable file': 'no_file' };
function showMessage(title, text, retry = false) {
  if (!P) return;
  logFailed(P.live?.failed || FAILS[title] || 'not_started');
  P.root.querySelector('.player')?.classList.remove('idle');
  mount($('#pc'), html`<div class="message"><h3>${title}</h3><p>${text}</p>
    <div class="actions" style="justify-content:center">${retry ? html`<button class="btn primary" data-a="retry">Try again</button>` : ''}
    <button class="btn" data-a="close">Back</button></div></div>`);
}

function updateTime() {
  if (!P?.info) return;
  const pos = position(), dur = duration();
  if (P.live) return;                   // no subtitles of our own yet, and nothing comes up next
  if (P.mini && Date.now() - (P.keptAt || 0) > 4000) keepMini();     // so a refresh lands within four seconds
  renderSubs(pos);
  upNext(pos, dur);
  if (Date.now() - P.lastReport > 10000 && !P.video.paused) report('playing');
}

function loop() {
  if (!P) return;
  updateTime();
  checkIntro();
  P.raf = requestAnimationFrame(loop);
}

function report(stateName) {
  if (!P?.info || P.live) return;      // nothing to remember: you cannot resume a broadcast
  P.lastReport = Date.now();
  const body = JSON.stringify({ item_id: P.itemId, position: position(), duration: duration(), state: stateName,
    play_id: P.playId, mode: P.mode, quality: P.quality,
    // 1.26.13: which device this is, by the name it was given — kept with the watch state for the
    // history Jarvis reads. Never fails the report: a name it cannot read is just left out.
    device: (() => { try { return deviceName(); } catch { return undefined; } })() });
  fetch('/api/progress', { method: 'POST', credentials: 'same-origin', keepalive: true,
    headers: { 'Content-Type': 'application/json' }, body }).catch(() => {});
}

function poke() {
  const el = P?.root.querySelector('.player');
  if (!el || P.mini) return;
  el.classList.remove('idle');
  clearTimeout(P.idleTimer);
  // A mouse keeps the controls up by resting on them, and takes itself away when it is done. A remote
  // has nothing to rest and nothing to take away, so the ring sits on a button and the controls never
  // leave the picture. They get a longer run while the ring is on them — long enough that they are
  // not snatched away mid-thought — and are then let go, with the ring taken off them so the arrows
  // go back to meaning what they mean over the picture. ▲ or ▼ brings both back at once.
  const onThem = () => { const a = document.activeElement; return !!(a && a !== el && el.contains(a)); };
  P.idleTimer = setTimeout(() => {
    if (!P || P.video.paused || P.panel || P.dragging
        || el.querySelector('.top:hover, .bottom:hover') || document.querySelector('.menu')) return;
    if (onThem()) document.activeElement.blur();
    el.classList.add('idle');
  }, onThem() ? 8000 : 3000);
}

// ---------------------------------------------------------------- subtitles
function parseVtt(text) {
  const cues = [];
  const toSec = (s) => {
    const p = s.trim().replace(',', '.').split(':').map(Number);
    return p.length === 3 ? p[0] * 3600 + p[1] * 60 + p[2] : p[0] * 60 + p[1];
  };
  for (const block of text.replace(/\r/g, '').split(/\n\n+/)) {
    const lines = block.split('\n');
    const i = lines.findIndex(l => l.includes('-->'));
    if (i < 0) continue;
    const [a, b] = lines[i].split('-->');
    const body = lines.slice(i + 1).join('\n').replace(/<[^>]+>/g, '').replace(/\{\\[^}]*\}/g, '').trim();
    const start = toSec(a), end = toSec(b.trim().split(/\s+/)[0]);
    if (body && Number.isFinite(start) && Number.isFinite(end)) cues.push({ start, end, text: body });
  }
  return cues.sort((x, y) => x.start - y.start);
}

let lastSubText = '';
function renderSubs(t) {
  const layer = $('#psub');
  if (!layer) return;
  let text = '';
  t -= P.subDelay;   // positive delay shows subtitles later
  if (P.cues.length) text = P.cues.filter(c => c.start <= t && c.end > t).map(c => c.text).join('\n');
  if (text === lastSubText) return;
  lastSubText = text;
  layer.innerHTML = text ? `<span>${text.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))}</span>` : '';
}

async function selectSubtitle(key) {
  const file = currentFile();
  const sub = file?.subtitles.find(s => s.key === key);
  if ((key || null) !== P.subtitleKey) logNote('subtitles', sub ? sub.language || sub.lang || 'on' : 'off');
  P.cues = [];
  P.subtitleKey = null;
  lastSubText = null;
  if (!sub) {
    if (P.burnedKey) { P.burnedKey = null; await load(position(), { keepPaused: !!P.pauseWho }); }
    return;
  }
  if (sub.image) {   // picture subtitles need the server to draw them into the video
    P.burnedKey = key;
    P.subtitleKey = key;
    await load(position(), { keepPaused: !!P.pauseWho });
    return;
  }
  if (P.burnedKey) { P.burnedKey = null; await load(position(), { keepPaused: !!P.pauseWho }); }
  P.subtitleKey = key;
  P.subDelay = Number(store.get(delayKey(file.id, key), '0')) || 0;
  try {
    const res = await fetch(`/api/subs/${file.id}/${encodeURIComponent(key)}.vtt`, { credentials: 'same-origin' });
    if (!res.ok) throw new Error((await res.json()).detail);
    if (P && P.subtitleKey === key) P.cues = parseVtt(await res.text());
  } catch (err) { toast(`Subtitles unavailable: ${err.message}`, 'error'); }
}

// Manual subtitle timing, remembered per file and subtitle track (for subtitles made for another cut
// or frame rate). Positive values show subtitles later, negative earlier.
const delayKey = (fileId, key) => `subDelay.${fileId}.${key}`;
function setSubDelay(value) {
  if (!P?.subtitleKey || P.burnedKey) return;
  P.subDelay = Math.round(Math.max(-600, Math.min(600, value)) * 100) / 100;
  store.set(delayKey(P.fileId, P.subtitleKey), String(P.subDelay));
  lastSubText = null;
  const label = $('#psubdelay');
  if (label) label.textContent = fmtDelay(P.subDelay);
  toast(P.subDelay ? `Subtitles ${P.subDelay > 0 ? 'later' : 'earlier'} by ${Math.abs(P.subDelay).toFixed(2)} s` : 'Subtitle timing reset');
}
const fmtDelay = (d) => `${d > 0 ? '+' : d < 0 ? '−' : ''}${Math.abs(d).toFixed(2)} s`;

const currentFile = () => (P.detail?.files || []).find(f => f.id === P.fileId);

// ---------------------------------------------------------------- panels
function closePanel() {
  P.panel = null;
  $('#ppanel-root').innerHTML = '';
  dockUpdate();
}

// ---- Playback settings (Plex style): one panel, a label and a value per line; values open a menu
const SPEEDS = [[0.5, '0.5×'], [0.75, '0.75×'], [1, 'Normal'], [1.25, '1.25×'], [1.5, '1.5×'], [1.75, '1.75×'], [2, '2×']];
const SUB_SIZES = [['small', 'Small', 0.75], ['normal', 'Normal', 1], ['large', 'Large', 1.3], ['huge', 'Huge', 1.65]];
const SUB_COLORS = [['white', 'White', '#ffffff'], ['yellow', 'Yellow', '#ffe14d'], ['cyan', 'Cyan', '#7ee8ff'], ['green', 'Green', '#9dff8a']];
const SUB_POS = [['bottom', 'Bottom'], ['top', 'Top']];
const autoplayOn = () => store.get('autoplay', '1') === '1';

function applySubStyle() {
  const layer = $('#psub');
  if (!layer) return;
  const size = SUB_SIZES.find(x => x[0] === store.get('subSize', 'normal')) || SUB_SIZES[1];
  const color = SUB_COLORS.find(x => x[0] === store.get('subColor', 'white')) || SUB_COLORS[0];
  layer.style.setProperty('--sub-scale', size[2]);
  layer.style.setProperty('--sub-color', color[2]);
  layer.classList.toggle('top', store.get('subPos', 'bottom') === 'top');
}

function qualityLabel(v) {
  const f = currentFile();
  if (v === 'original') {
    const bits = [f?.bitrate ? `${(f.bitrate / 1e6).toFixed(1)} Mbps` : '', f?.resolution ? `${f.resolution}${/^(720|1080|1440)p|4K$/.test(f.resolution) ? ' HD' : ''}` : ''].filter(Boolean);
    return `Original${bits.length ? ` (${bits.join(', ')})` : ''}`;
  }
  return (QUALITIES.find(q => q[0] === v) || [v, v])[1];
}
const audioLabel = (a) => (a ? `${langName(a.lang || a.language)} (${(a.codec || '').toUpperCase()} ${channels(a.channels)})${a.title ? ` · ${a.title}` : ''}` : 'None');
// A television has no file to pick from, so the upload is offered everywhere but there.
const canUpload = () => !tvMode() && !document.documentElement.classList.contains('tv');
const subLabel = (s) => (s ? `${langName(s.lang || s.language)} (${s.image ? 'picture' : (s.codec || (s.external ? 'file' : 'text')).toUpperCase()})${s.forced ? ' forced' : ''}${s.provider === 'upload' ? ' · uploaded' : s.downloaded ? ' · online' : ''}` : 'None');

function settingsPanel(root) {
  const file = currentFile();
  const audio = file?.audio || [];
  const curAudio = audio.find(a => a.index === (P.info?.audio_index ?? audio[0]?.index)) || audio[0];
  const sub = (file?.subtitles || []).find(s => s.key === P.subtitleKey);
  const textSub = sub && !P.burnedKey;
  const dd = (key, label, disabled = false) => html`<button type="button" class="pset-dd" data-ps="${key}" ${disabled ? 'disabled' : ''}>${label}<span class="caret">▾</span></button>`;
  const speed = (SPEEDS.find(x => x[0] === (P.video.playbackRate || 1)) || [1, `${P.video.playbackRate}×`])[1];
  const rows = [
    ['Quality', dd('quality', qualityLabel(P.quality))],
    ['Playback speed', dd('speed', speed)],
    ['Audio stream', audio.length > 1 ? dd('audio', audioLabel(curAudio)) : html`<span class="pset-static">${audioLabel(curAudio)}</span>`],
    ['Subtitles', dd('subs', subLabel(sub))],
    ['Subtitle color', dd('subColor', (SUB_COLORS.find(x => x[0] === store.get('subColor', 'white')) || SUB_COLORS[0])[1], !textSub), !textSub],
    ['Subtitle position', dd('subPos', (SUB_POS.find(x => x[0] === store.get('subPos', 'bottom')) || SUB_POS[0])[1], !textSub), !textSub],
    ['Subtitle size', dd('subSize', (SUB_SIZES.find(x => x[0] === store.get('subSize', 'normal')) || SUB_SIZES[1])[1], !textSub), !textSub],
    ['Subtitles offset', html`<span class="pset-offset"><button type="button" data-delay="-0.25" ${textSub ? '' : 'disabled'} title="Earlier (G)">−</button>
      <b id="psubdelay">${fmtDelay(P.subDelay)}</b><button type="button" data-delay="0.25" ${textSub ? '' : 'disabled'} title="Later (H)">+</button>
      <button type="button" data-delay="reset" ${textSub ? '' : 'disabled'} title="Reset">⟲</button></span>`, !textSub],
    ['Auto play', html`<input type="checkbox" class="pset-check" id="pautoplay" ${autoplayOn() ? 'checked' : ''} aria-label="Play the next episode by itself">`],
  ];
  mount(root, html`<div class="ppanel pset" role="dialog" aria-label="Playback settings">
    <h3>Playback settings</h3>
    <div class="pset-grid">${rows.map(([l, v, off]) => html`<div class="pset-l ${off ? 'off' : ''}">${l}</div><div class="pset-v">${v}</div>`)}</div>
  </div>`);
  root.querySelector('#pautoplay').addEventListener('change', (e) => store.set('autoplay', e.target.checked ? '1' : '0'));
}

function settingsMenu(kind, anchor) {
  const file = currentFile();
  const redraw = () => { if (P?.panel === 'settings') settingsPanel($('#ppanel-root')); };
  const tick = (on, label) => `${label}${on ? '  ✓' : ''}`;
  let items = [];
  if (kind === 'quality') {
    // Only the ones that would actually do something. A 720x544 film offered "1080p · 10 Mbps" does
    // not become 1080p by being asked: the server sees that the file already fits inside that budget
    // and repackages it untouched, correctly — but the menu had already promised otherwise, and then
    // the panel reported "quality 1080p" over a 544-line picture. Picking it looked like a broken
    // encoder, which is how it was reported. See `fitsQuality`.
    items = QUALITIES.filter(([v]) => v === P.quality || !fitsQuality(v, currentFile()))
      .map(([v]) => ({ label: tick(v === P.quality, qualityLabel(v)), action: () => {
        P.quality = v; logNote('quality', v); store.set('quality', v); load(position(), { keepPaused: P.video.paused }).then(redraw);
      } }));
  } else if (kind === 'speed') {
    items = SPEEDS.map(([v, l]) => ({ label: tick(v === (P.video.playbackRate || 1), l), action: () => {
      P.speed = v; P.video.playbackRate = v; P.video.defaultPlaybackRate = v; redraw();
    } }));
  } else if (kind === 'audio') {
    const cur = P.info?.audio_index ?? file?.audio[0]?.index;
    items = (file?.audio || []).map(a => ({ label: tick(a.index === cur, audioLabel(a)), action: () => {
      logNote('audio', a.language || a.lang || '');
      useAudio(a);
      keepAudio(a);
      load(position(), { keepPaused: P.video.paused }).then(redraw);
    } }));
  } else if (kind === 'subs') {
    items = [{ label: tick(!P.subtitleKey, 'None'), action: () => selectSubtitle(null).then(redraw) },
      ...(file?.subtitles || []).map(s => ({ label: tick(s.key === P.subtitleKey, `${subLabel(s)}${s.title && !s.downloaded ? ` · ${s.title.slice(0, 40)}` : ''}`),
        action: () => selectSubtitle(s.key).then(redraw) })),
      ...(state.features?.subtitles_online || canUpload() ? [{ sep: true }] : []),
      ...(state.features?.subtitles_online ? [{ label: 'Search online…', action: () => { P.panel = null; openPanel('subsearch'); } }] : []),
      ...(canUpload() ? [{ label: 'Upload…', action: () => { P.panel = null; openPanel('subupload'); } }] : [])];
  } else {
    const list = { subColor: SUB_COLORS, subPos: SUB_POS, subSize: SUB_SIZES }[kind];
    const cur = store.get(kind, list[0 + (kind === 'subSize')][0]);
    items = list.map(([v, l]) => ({ label: tick(v === cur, l), action: () => { store.set(kind, v); applySubStyle(); redraw(); } }));
  }
  popMenu(anchor, items);
}

// ---- Play queue: this episode and the ones after it (Plex style)
async function queuePanel(root) {
  mount(root, html`<div class="ppanel pqueue"><div class="pq-head"><div><h3>Play Queue</h3><div class="pq-n">…</div></div></div><div class="pq-list"></div></div>`);
  const d = P.detail;
  let items = [d];
  if (d?.kind === 'episode' && d.show_id) {
    try {
      P.queue = P.queue && P.queue.show === d.show_id ? P.queue : { show: d.show_id, data: await api.get(`/api/items/${d.show_id}`) };
      const seasons = P.queue.data.seasons || [];
      const all = seasons.filter(s => (d.season === 0 ? s.season === 0 : s.season !== 0)).flatMap(s => s.episodes.map(e => ({ ...e, season: s.season })));
      const at = all.findIndex(e => e.id === d.id);
      items = at >= 0 ? all.slice(at, at + 100) : [d];
    } catch { /* just this one */ }
  }
  if (!P || P.panel !== 'queue') return;
  const show = d?.show_title || P.queue?.data?.title || d?.title || '';
  root.querySelector('.pq-n').textContent = `${items.length} item${items.length === 1 ? '' : 's'}`;
  mount(root.querySelector('.pq-list'), items.map((e, i) => {
    const pic = e.thumb || e.backdrop || e.poster;
    const mins = e.runtime ? `${e.runtime}min` : '';
    return html`<button type="button" class="pq-item ${i === 0 ? 'now' : ''}" data-queue="${e.id}">
      <span class="pq-mark">${i === 0 ? '•••' : ''}</span>
      <span class="pq-pic">${pic ? html`<img loading="lazy" src="${img(pic, 300)}" alt="">` : ''}</span>
      <span class="pq-text"><b>${e.kind === 'episode' ? show : e.title}</b><span>${e.kind === 'episode' ? `S${e.season} · E${e.index ?? '?'} — ${e.title}` : (e.year || '')}</span></span>
      <span class="pq-dur">${mins}</span></button>`;
  }));
}

function openPanel(kind) {
  if (P.panel === kind) return closePanel();
  if (kind === 'tracks' || kind === 'quality') kind = 'settings';
  if (P.panel === kind) return closePanel();
  P.panel = kind;
  const file = currentFile();
  const root = $('#ppanel-root');
  dockUpdate();
  if (kind === 'settings') { settingsPanel(root); return; }
  if (kind === 'queue') { queuePanel(root); return; }
  if (kind === 'subupload') {
    mount(root, html`<div class="ppanel wide"><div><h4>Upload subtitles</h4><div id="psubupload"></div>
      <button class="opt" data-a="tracks" style="margin-top:8px">${icon('back')} Back to tracks</button></div></div>`);
    subtitleUpload($('#psubupload'), { itemId: P.itemId, fileId: P.fileId, onDone: (subs) => {
      file.subtitles.push(...subs);
      closePanel();
      selectSubtitle(subs[0].key);
    } });
    return;
  }
  if (kind === 'subsearch') {
    mount(root, html`<div class="ppanel wide"><div><h4>Find subtitles online</h4><div id="psubsearch"></div>
      <button class="opt" data-a="tracks" style="margin-top:8px">${icon('back')} Back to tracks</button></div></div>`);
    subtitleSearch($('#psubsearch'), { itemId: P.itemId, fileId: P.fileId, onDone: (sub) => {
      file.subtitles.push(sub);
      closePanel();
      selectSubtitle(sub.key);
    } });
    return;
  }
  if (kind === 'tracks') {
    const curAudio = P.info?.audio_index ?? file?.audio[0]?.index;
    mount(root, html`<div class="ppanel">
      <div><h4>Audio</h4>${(file?.audio || []).map(a => html`<button class="opt ${a.index === curAudio ? 'sel' : ''}" data-audio="${a.index}">
        ${langName(a.lang || a.language)}${a.title ? ` · ${a.title}` : ''} <span style="color:var(--faint)">${channels(a.channels)} ${(a.codec || '').toUpperCase()}</span></button>`)}
        ${file?.audio.length ? '' : html`<p class="note">No audio track</p>`}</div>
      <div><h4>Subtitles</h4><button class="opt ${!P.subtitleKey ? 'sel' : ''}" data-sub="">Off</button>
        ${(file?.subtitles || []).map(s => html`<button class="opt ${s.key === P.subtitleKey ? 'sel' : ''}" data-sub="${s.key}">
          ${langName(s.lang || s.language)}${s.title && !s.downloaded ? ` · ${s.title.slice(0, 40)}` : ''}${s.forced ? ' (forced)' : ''}${s.provider === 'upload' ? ' · uploaded' : s.downloaded ? ' · online' : s.external ? ' · file' : ''}</button>`)}
        ${P.subtitleKey && !P.burnedKey ? html`<div class="subdelay"><span>Timing</span>
          <button class="pbtn sm" data-delay="-0.25" title="Show subtitles earlier (G)">−</button>
          <b id="psubdelay">${fmtDelay(P.subDelay)}</b>
          <button class="pbtn sm" data-delay="0.25" title="Show subtitles later (H)">+</button>
          <button class="pbtn sm reset" data-delay="reset" title="Reset">0</button></div>` : ''}
        ${state.features?.subtitles_online ? html`<button class="opt search-online" data-a="subsearch">${icon('search')} Search online…</button>` : ''}
        ${canUpload() ? html`<button class="opt search-online" data-a="subupload">${icon('plus')} Upload…</button>` : ''}
        ${(file?.subtitles || []).some(s => s.image) ? html`<p class="note">Picture-based subtitles are drawn into the video by the server.</p>` : ''}</div>
    </div>`);
  } else {
    mount(root, html`<div class="ppanel single"><div><h4>Quality</h4>
      ${QUALITIES.map(([v, l]) => html`<button class="opt ${v === P.quality ? 'sel' : ''}" data-quality="${v}">${l}</button>`)}
      <p class="note" style="margin-top:8px">${P.info ? `${modeLabel(P.mode)}: ${P.info.reason}` : ''}</p></div></div>`);
  }
}

const modeLabel = (m) => ({ direct: 'Direct play', remux: 'Direct stream', transcode: 'Converting' }[m] || m);

function renderStats() {
  const root = $('#pstats-root');
  if (!P.stats || !P.info) { root.innerHTML = ''; return; }
  const f = P.info.file, a = f.audio.find(x => x.index === P.info.audio_index) || f.audio[0];
  const v = P.video;
  const ahead = (() => { const b = v.buffered; for (let i = 0; i < b.length; i++) if (b.start(i) <= v.currentTime && b.end(i) >= v.currentTime) return b.end(i) - v.currentTime; return 0; })();
  mount(root, html`<div class="stats">
    <div><b>${modeLabel(P.mode)}</b> — ${P.info.reason}</div>
    <div>Source: ${f.resolution} ${(f.video_codec || '').toUpperCase()}${f.hdr ? ' HDR' : ''} · ${(f.container || '').toUpperCase()} · ${f.bitrate ? (f.bitrate / 1e6).toFixed(1) + ' Mbps' : ''}</div>
    <div>Audio: ${a ? `${langName(a.lang || a.language)} ${channels(a.channels)} ${(a.codec || '').toUpperCase()}` : 'none'}</div>
    <div>Playing: ${v.videoWidth}×${v.videoHeight} · quality ${P.quality}${P.info.encoder ? ` · encoder ${P.info.encoder}` : ''}</div>
    <div>Buffered ahead: ${ahead.toFixed(0)} s${P.mode !== 'direct' ? ` · stream starts at ${fmtTime(P.offset)}` : ''}</div>
  </div>`);
}

// ---------------------------------------------------------------- up next
function upNext(pos, dur) {
  const root = $('#pupnext-root');
  if (!autoplayOn()) { if (root.innerHTML) root.innerHTML = ''; return; }
  const nextId = P.info?.next_id;
  const remaining = dur - pos;
  if (!nextId || P.upNextDismissed || dur < 120 || remaining > 25) {
    if (root.innerHTML) root.innerHTML = '';
    return;
  }
  if (!root.innerHTML) {
    mount(root, html`<div class="up-next"><div class="lbl">Next episode</div><div class="ttl" id="un-title">Up next</div>
      <div class="ring"><i id="un-ring" style="width:0"></i></div>
      <div class="actions"><button class="btn primary small" data-a="next">${icon('play')}Play now</button>
      <button class="btn small" data-a="dismiss">Keep watching</button></div></div>`);
    api.get(`/api/items/${nextId}`).then(n => {
      const el = $('#un-title');
      if (el) el.textContent = `S${n.season}:E${n.index} · ${n.title}`;
    }).catch(() => {});
  }
  const ring = $('#un-ring');
  if (ring) ring.style.width = `${Math.min(100, (25 - remaining) / 25 * 100)}%`;
}

function playNext() {
  const nextId = P?.info?.next_id;
  if (!nextId) return;
  report('stopped');
  if (P.mini) { openPlayer(nextId, { returnTo: 'back', mini: true }); return; }     // stays small
  location.replace(`#/play/${nextId}`);
}

// ---------------------------------------------------------------- events
function act(a, el) {
  const v = P.video;
  switch (a) {
    case 'close': return P.mini ? closePlayer({ navigate: false }) : closePlayer();
    case 'minimize': return minimizePlayer();
    case 'details': return openDetails();
    case 'expand': return expandPlayer();
    case 'toggle': return v.paused ? playByHand() : pauseBy('you');
    case 'back10': return skipBy(-10);
    case 'fwd10': return skipBy(10);
    case 'mute': v.muted = !v.muted; store.set('muted', v.muted ? '1' : '0'); return;
    case 'next': return playNext();
    case 'dismiss': P.upNextDismissed = true; $('#pupnext-root').innerHTML = ''; return;
    case 'tracks': case 'quality': return openPanel(a);
    case 'subsearch': P.panel = null; return openPanel('subsearch');
    case 'subupload': P.panel = null; return openPanel('subupload');
    case 'stats': P.stats = !P.stats; return renderStats();
    case 'retry':
      if (P.live) { P.live.mends = []; P.live.converted = false; return reopen(); }     // start the channel again from scratch
      P.forceHls = P.forceHls || P.mode === 'direct';
      return load(position());
    case 'fullscreen':
      if (appFs()) setAppFull(!P.appFull);
      else if (document.fullscreenElement) { screen.orientation?.unlock?.(); document.exitFullscreen(); }
      else if (P.root.querySelector('.player').requestFullscreen) {
        P.root.querySelector('.player').requestFullscreen({ navigationUI: 'hide' })
          .then(() => { if (isTouch() && P.video.videoWidth > P.video.videoHeight) screen.orientation?.lock?.('landscape').catch(() => {}); })
          .catch(() => {});
      } else if (P.video.webkitEnterFullscreen) P.video.webkitEnterFullscreen();     // iPhone: the system player
  }
}

function wire() {
  const el = P.root.querySelector('.player');
  const v = P.video;
  el.addEventListener('click', (e) => {
    if (e.target.closest('.sheet-back, .menu, .modal-back')) return;       // menus and sheets shown in full screen
    const b = e.target.closest('[data-a]');
    if (b) { if (b.tagName === 'A') e.preventDefault(); act(b.dataset.a, b); poke(); return; }
    const audio = e.target.closest('[data-audio]');
    if (audio) {
      const idx = Number(audio.dataset.audio);
      const a = currentFile()?.audio.find(x => x.index === idx);
      logNote('audio', currentFile()?.audio.find((a) => a.index === idx)?.language || '');
      if (a) { useAudio(a); keepAudio(a); }
      closePanel();
      return load(position(), { keepPaused: v.paused });
    }
    const ps = e.target.closest('[data-ps]');
    if (ps) { settingsMenu(ps.dataset.ps, ps); return; }
    const qi = e.target.closest('[data-queue]');
    if (qi) {
      const id = Number(qi.dataset.queue);
      closePanel();
      if (id !== P.itemId) { report('stopped'); openPlayer(id, { returnTo: P.returnTo }); }
      return;
    }
    const delay = e.target.closest('[data-delay]');
    if (delay) { setSubDelay(delay.dataset.delay === 'reset' ? 0 : P.subDelay + Number(delay.dataset.delay)); return; }
    const sub = e.target.closest('[data-sub]');
    if (sub) { closePanel(); return selectSubtitle(sub.dataset.sub || null); }
    const q = e.target.closest('[data-quality]');
    if (q) { P.quality = q.dataset.quality; logNote('quality', P.quality); store.set('quality', P.quality); closePanel(); return load(position(), { keepPaused: v.paused }); }
    if (P.mini) { expandPlayer(); return; }                  // mini player: a click on the picture opens it again
    if (P.panel && !e.target.closest('.ppanel')) { closePanel(); return; }
    if (el.classList.contains('touch')) return;          // touch: taps are handled below
    if (e.target === v || e.target.closest('.center')) { v.paused ? playByHand() : pauseBy('you'); }
  });
  el.addEventListener('dblclick', (e) => { if (!el.classList.contains('touch') && (e.target === v || e.target.closest('.center'))) act('fullscreen'); });
  el.addEventListener('mousemove', (e) => { if (!el.classList.contains('touch')) poke(); });

  // Touch: one tap shows or hides the controls, a double tap on the left or right side jumps 10 s
  // (each further tap adds 10 s), like the YouTube and Netflix apps.
  let lastTap = 0, tapTimer = 0, streak = 0, streakSide = '';
  el.addEventListener('pointerup', (e) => {
    if (e.pointerType === 'mouse' || P?.panel || P?.mini || e.target.closest('.sheet-back, .menu, .modal-back')) return;
    if (!e.isPrimary || Date.now() - (P.pinchedAt?.() || 0) < 400) return;      // the fingers of a pinch
    const onPicture = e.target === v || e.target.classList.contains('chrome') || e.target.classList.contains('center')
      || e.target.classList.contains('transport') || e.target.classList.contains('subtitle-layer');
    if (!onPicture) { poke(); return; }
    const now = Date.now();
    const side = e.clientX < innerWidth * 0.38 ? 'left' : e.clientX > innerWidth * 0.62 ? 'right' : '';
    if (now - lastTap < 320 && side) {
      clearTimeout(tapTimer);
      streak = streakSide === side ? streak + 1 : 1;
      streakSide = side;
      skipBy(side === 'left' ? -10 : 10);
      flash(side, streak * 10);
      lastTap = now;
      return;
    }
    lastTap = now;
    streak = 0; streakSide = '';
    clearTimeout(tapTimer);
    tapTimer = setTimeout(() => {
      if (el.classList.contains('idle') || v.paused) poke();
      else { clearTimeout(P.idleTimer); el.classList.add('idle'); }
      if (el.classList.contains('idle') && v.paused) el.classList.remove('idle');
    }, 260);
  });
  el.addEventListener('touchstart', (e) => { if (!e.target.closest('.chrome button, .seek, .ppanel')) return; poke(); }, { passive: true });

  // Two fingers, like Netflix: spread them to fill the screen (the edges of the picture are cut off), pinch them to
  // see the whole picture again. Remembered on this device.
  let pinch0 = 0, pinchEnd = 0;
  const gap = (t) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);
  el.addEventListener('touchstart', (e) => {
    if (e.touches.length === 2 && !P?.mini && !e.target.closest('.ppanel, .sheet-back, .menu')) pinch0 = gap(e.touches);
  }, { passive: true });
  el.addEventListener('touchmove', (e) => {
    if (!pinch0 || e.touches.length !== 2) return;
    const r = gap(e.touches) / pinch0;
    if (r > 1.18 || r < 0.85) {
      pinch0 = 0; pinchEnd = Date.now();
      setZoom(r > 1);
    }
  }, { passive: true });
  el.addEventListener('touchend', (e) => { if (e.touches.length < 2 && pinch0) { pinch0 = 0; pinchEnd = Date.now(); } }, { passive: true });
  P.pinchedAt = () => pinchEnd;

  const playIcons = (name) => ['#pplay2'].forEach(id => { const b = $(id); if (b) mount(b, icon(name)); });
  v.addEventListener('play', () => {
    if (P) {
      P.pauseWho = null; P.restoredPaused = false;
      const was = P.pausedAt;
      P.pausedAt = 0;
      if (was && !P.inLoad && Date.now() - was >= STALE_PAUSE) afterLongPause(P);     // 1.28.1
    }
    playIcons('pause'); poke(); keepAwake(true); keepMini();
    if (P?.logPaused) { P.logPaused = false; logResume(); }
  });
  v.addEventListener('pause', () => {
    if (P?.live && !P.inLoad && !v.ended) pausedLive();
    if (P && !P.inLoad && !v.ended) { P.pausedAt = Date.now(); if (!P.logPaused) { P.logPaused = true; logPause(P.pauseWho); } }
    playIcons('play'); el.classList.remove('idle'); report('paused'); keepAwake(false); keepMini();
    // 1.26.14: a pause nobody named — not a button, a key, a command, a stop, the end of the film or a
    // stream being rebuilt — is the device's own doing. "Never paused unless I said pause": play again.
    if (P && !P.pauseWho && !v.ended && !P.inLoad) setTimeout(guardPause, 400);
  });
  v.addEventListener('waiting', () => { showSpinner(true); logWaiting(v.paused || v.seeking); });
  v.addEventListener('timeupdate', () => {      // has this stream shown a moving picture yet? (convertInstead)
    if (!P || P.video !== v || P.shownOnce || v.paused || v.seeking || v.readyState < 3) return;
    if (P.shownFrom == null) P.shownFrom = v.currentTime;
    else if (v.currentTime > P.shownFrom + 0.3) P.shownOnce = true;
  });
  v.addEventListener('timeupdate', () => { if (!v.paused && !v.seeking) logMoving(v.currentTime); });
  v.addEventListener('seeking', () => showSpinner(true));
  v.addEventListener('playing', () => showSpinner(false));
  v.addEventListener('seeked', () => showSpinner(false));
  v.addEventListener('canplay', () => showSpinner(false));
  v.addEventListener('ended', () => {
    if (P?.live?.back) { reopen(); return; }                 // the end of this stream of the past, not of the past
    if (P.mode !== 'direct' && P.offset + v.duration < duration() - 5) return;  // stream gap, not the real end
    report('stopped');
    if (P.info?.next_id && !P.upNextDismissed && autoplayOn()) playNext();
    else closePlayer();
  });
  v.addEventListener('error', () => {
    if (!P) return;
    tvNote('play', `the picture reported error ${v.error?.code ?? '?'} ${v.error?.message || ''}`);
    if (P.live) { mendLive(`error ${v.error?.code ?? '?'} ${v.error?.message || ''}`); return; }
    if (P.hls) return;
    if (P.mode === 'direct' && !P.forceHls) {   // the browser refused the file: let the server repackage it
      P.forceHls = true;
      load(position(), { keepPaused: !!P.pauseWho });      // a pause someone chose survives the repair
      return;
    }
    showMessage("This video can't play", 'The browser could not decode the stream.', true);
  });
  document.addEventListener('keydown', onKey, true);
  document.addEventListener('fullscreenchange', onFs);
  P.raf = requestAnimationFrame(loop);
  P.statsTimer = setInterval(() => { if (P?.stats) renderStats(); }, 1000);
  poke();
}

function setZoom(on, quiet = false) {
  const el = P?.root.querySelector('.player');
  if (!el) return;
  el.classList.toggle('zoomed', on);
  store.set('zoom', on ? '1' : '0');
  if (quiet) return;
  const z = $('#pzoom');
  if (!z) return;
  z.textContent = on ? 'Zoomed to fill' : 'Original';
  z.classList.remove('on'); void z.offsetWidth; z.classList.add('on');
}

function flash(side, secs) {
  const f = $(side === 'left' ? '#pflash-l' : '#pflash-r');
  if (!f) return;
  f.textContent = `${side === 'left' ? '−' : '+'}${secs} s`;
  f.classList.remove('on'); void f.offsetWidth; f.classList.add('on');
}

function onFs() {
  const b = $('#pfs');
  if (b) mount(b, icon(isFull() ? 'exitfs' : 'fullscreen'));
}

function onKey(e) {
  if (!P || P.mini || e.target.closest?.('input, select, textarea, .modal')) return;
  const v = P.video;
  const k = e.key;
  const handled = {
    ' ': () => act('toggle'), k: () => act('toggle'),
    ArrowLeft: () => skipBy(-10), ArrowRight: () => skipBy(10),
    j: () => skipBy(-10), l: () => skipBy(10),
    ArrowUp: () => { v.volume = Math.min(1, v.volume + 0.1); v.muted = false; },
    ArrowDown: () => { v.volume = Math.max(0, v.volume - 0.1); },
    f: () => act('fullscreen'), m: () => act('mute'), n: () => playNext(),
    g: () => setSubDelay(P.subDelay - 0.05), h: () => setSubDelay(P.subDelay + 0.05),
    G: () => setSubDelay(P.subDelay - 0.5), H: () => setSubDelay(P.subDelay + 0.5),
    c: () => {
      const subs = currentFile()?.subtitles.filter(s => s.text) || [];
      if (P.subtitleKey) selectSubtitle(null);
      else if (subs.length) selectSubtitle((subs.find(s => sameLang(s.lang, state.prefs?.subtitle_lang)) || subs[0]).key);
    },
    Escape: () => { if (P.panel) closePanel(); else if (!isFull()) closePlayer(); },
  }[k];
  if (handled) { e.preventDefault(); e.stopPropagation(); handled(); poke(); }
}

// Leaving the page — a reload, the tab sent to another address, the tab closed — has to let the server go
// too (1.32.3). It used to say "stopped" and leave the stream running for nobody until the server's own
// clean-up found it, ninety seconds or more later: Jarvis moving the PC from film to film ("next", 11 Dec)
// left one conversion behind per film. A mini player put back after a reload starts a stream of its own.
window.addEventListener('pagehide', () => {
  if (!P) return;
  report('stopped');
  if (P.sessionId) fetch(`/api/hls/${P.sessionId}`, { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
  if (P.live?.feedId) fetch(`/api/livetv/live/${P.live.feedId}?token=${encodeURIComponent(P.live.token)}`,
    { method: 'DELETE', credentials: 'same-origin', keepalive: true }).catch(() => {});
});
