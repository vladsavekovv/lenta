// Browsing views: home, library, details, search, people, my list.
import { ZOOM } from './zoom.js';
import { countryName } from './countries.js';
import { api } from './api.js';
import { state, refreshView, moveLibrary, restoringScroll } from './app.js';
import { playTracks, currentTrackId, playBook, currentBookId, bookPosition, jumpToChapter, musicPaused, toggleMusic } from './music.js';
import { adminItemMenu, libraryMenu } from './admin.js';
import { onCleanup, openTrailer, stageHtml, startExtras, startHomeTrailer, stopHomeTrailer, wireStage } from './extras.js';
import { openSubtitleDialog } from './subtitles.js';
import { openAudioDialog, openVideoDialog } from './tracks.js';
import { tracksChanged } from './player.js';
import { tvMode } from './tv.js';
import { placeHint } from './tv-place.js';
import { nearGrid, nearRows } from './tv-rows.js';
import { guideMissing } from './livetv.js';
import { search } from './search.js';
import { collection, themedCard, themedRow } from './themed.js';
import { backMark,
  $, $$, cardFor, channels, esc, fmtBytes, fmtRuntime, fmtTime, genPoster, html, icon, img, itemHref, lang, mount,
  genreRow, popMenu, posterCard, raw, row, safeUrl, squareCard, landscapeCard, toast, modal, wideArt, nfx,
  nfxBillboard, outnowCard,
} from './ui.js';

const view = () => $('#view');

function playLabel(play) {
  if (!play) return 'Play';
  if (play.action === 'resume') return play.season != null ? `Resume S${play.season}:E${play.episode}` : 'Resume';
  if (play.action === 'next' || (play.action === 'start' && play.season != null))
    return `Play S${play.season}:E${play.episode}`;
  if (play.action === 'rewatch') return 'Watch again';
  return 'Play';
}

function metaLine(d, extras = []) {
  const parts = [];
  if (d.year) parts.push(html`<span>${d.year}</span>`);
  if (d.certification) parts.push(html`<span class="cert">${d.certification}</span>`);
  if (d.kind === 'show' && d.seasons) {
    const n = d.seasons.filter(s => s.season !== 0).length;
    parts.push(html`<span>${n} season${n === 1 ? '' : 's'}</span>`);
  } else if (d.kind === 'show' && d.child_count) {
    parts.push(html`<span>${d.child_count} season${d.child_count === 1 ? '' : 's'}</span>`);
  } else if (d.runtime) parts.push(html`<span>${fmtRuntime(d.runtime)}</span>`);
  if (d.rating) parts.push(html`<span class="score" title="TMDB rating">${d.rating.toFixed(1)}</span>`);
  return html`<div class="meta">${parts}${extras}</div>`;
}

// ---------------------------------------------------------------- home
// The billboard's second information line (some themes): Movie · Action · 2025 · 1h 23m · 16+
function heroMeta(h) {
  const parts = [h.kind === 'show' ? 'Series' : 'Movie'];
  const genres = Array.isArray(h.genres) ? h.genres : [];
  if (genres[0]) parts.push(genres[0]);
  if (h.year) parts.push(String(h.year));
  if (h.kind === 'show' && h.child_count) parts.push(`${h.child_count} season${h.child_count === 1 ? '' : 's'}`);
  else if (h.runtime) parts.push(fmtRuntime(h.runtime));
  return html`<div class="hero-meta">${parts.map(p => html`<span>${p}</span>`)}${h.certification ? html`<span class="cert">${h.certification}</span>` : ''}</div>`;
}

// Little labels in the billboard's corner (some themes): new in the library, rating
function heroBadges(h) {
  const added = h.added_at ? (typeof h.added_at === 'number' ? h.added_at * (h.added_at < 1e12 ? 1000 : 1) : Date.parse(h.added_at)) : 0;
  const recent = added && Date.now() - added < 30 * 86400000;
  const badges = [];
  if (recent) badges.push(html`<span class="hb new"><img class="hb-mark" src="img/lenta-mark.png" alt="">Recently added</span>`);
  if (h.rating) badges.push(html`<span class="hb score"><b>★</b>${h.rating.toFixed(1)}</span>`);
  return badges.length ? html`<div class="hero-badges">${badges}</div>` : '';
}

// The page takes on the colour of the billboard picture (some themes use it as their background)
export function tintFromPicture(url) {
  if (!url) return;
  const im = new Image();
  im.onload = () => {
    try {
      const c = document.createElement('canvas'); c.width = 24; c.height = 14;
      const x = c.getContext('2d'); x.drawImage(im, 0, 0, 24, 14);
      const d = x.getImageData(0, 0, 24, 14).data;
      let r = 0, g = 0, b = 0, n = 0;
      for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i + 1]; b += d[i + 2]; n++; }
      r /= n; g /= n; b /= n;
      const k = 70 / Math.max(r, g, b, 1);                 // keep the hue, make it dark
      const f = (v) => Math.round(Math.min(255, v * k * .75 + 14));
      document.documentElement.style.setProperty('--hero-tint', `rgb(${f(r)}, ${f(g)}, ${f(b)})`);
    } catch { /* picture from another site: keep the plain background */ }
  };
  im.src = url;
}

// Phones (Netflix): the Netflix app's billboard — a framed card with the poster, the logo, a line of tags and
// two buttons side by side, white Play and grey My List. The picture opens the title's page.
function nfxHero(h) {
  const art = h.poster || h.backdrop || h.thumb;
  const genres = Array.isArray(h.genres) ? h.genres.slice(0, 3) : [];
  const tags = [h.kind === 'show' ? 'Series' : 'Movie', ...genres];
  const label = !h.play ? 'Play' : h.play.action === 'resume' ? 'Resume'
    : h.play.action === 'start' && h.kind === 'movie' ? 'Play Movie' : playLabel(h.play);
  return html`<section class="hero nfx-hero" data-art="${img(art, 342)}">
    <a class="nh-link" href="#/item/${h.id}" aria-label="${h.title}">
      <div class="art" style="background-image:url('${img(art, 780)}')"></div></a>
    <div class="hero-body nh-body">
      ${h.logo ? html`<img class="logo" src="${img(h.logo, 780)}" alt="${h.title}">` : html`<h1 class="marquee">${h.title}</h1>`}
      <div class="nh-tags">${tags.map(t => html`<span>${t}</span>`)}</div>
      <div class="nh-actions">
        ${h.play ? html`<a class="nh-btn play" href="#/play/${h.play.item_id}">${icon('play')}<span>${label}</span></a>` : ''}
        <button type="button" class="nh-btn list ${h.in_watchlist ? 'on' : ''}" data-hero-list="${h.id}" aria-pressed="${h.in_watchlist ? 'true' : 'false'}">
          ${icon(h.in_watchlist ? 'check' : 'plus')}<span>My List</span></button>
      </div>
    </div></section>`;
}

function hero(h) {
  if (!h) return '';
  if (nfxBillboard()) return nfxHero(h);
  const art = h.backdrop || h.thumb;
  return html`<section class="hero" data-art="${img(art, 1920)}">
    <div class="art" style="background-image:url('${img(art, 1920)}')"></div>
    ${heroBadges(h)}
    <div class="hero-body">
      ${h.logo ? html`<img class="logo" src="${img(h.logo, 780)}" alt="${h.title}">` : html`<h1 class="marquee">${h.title}</h1>`}
      ${metaLine(h)}${heroMeta(h)}
      ${h.overview ? html`<p class="overview clamp-3">${h.overview}</p>` : ''}
      <div class="actions">
        ${h.play ? html`<a class="btn primary" href="#/play/${h.play.item_id}">${icon('play')}${playLabel(h.play)}</a>` : ''}
        <a class="btn ghost" href="#/item/${h.id}">${icon('info')}More info</a>
      </div>
    </div></section>`;
}

async function home() {
  if (!state.libraries.length) {
    mount(view(), html`<div class="page"><div class="empty"><h3>No libraries yet</h3>
      ${state.user.is_admin
        ? html`<p>Point LENTA at the folders that hold your movies, shows, music or photos and it will organise them here.</p>
               <a class="btn primary" href="#/settings/libraries">Add a library</a>`
        : html`<p>An administrator hasn't shared any libraries with you yet.</p>`}</div></div>`);
    return;
  }
  const data = await api.get('/api/home');
  if (!data.rows.length) {
    mount(view(), html`<div class="page"><div class="empty"><h3>Your libraries are empty for now</h3>
      <p>If you just added a library, LENTA is still scanning it. Titles appear here as soon as they are read.</p>
      ${state.user.is_admin ? html`<a class="btn" href="#/settings/dashboard">See scan progress</a>` : ''}</div></div>`);
    return;
  }
  // A streaming row's whole purpose is to open somebody else's app in a new tab, which a television
  // cannot usefully do: Tizen has no second tab to open and no browser to return from. Rather than
  // show cards that go nowhere, the rows are left off there. (Launching the set's own Netflix app by
  // id would be the right answer, and is a job of its own.)
  const rows = tvMode() ? data.rows.filter(r => r.items[0]?.kind !== 'streaming') : data.rows;
  if (!rows.length) return mount(view(), html`<div class="page"><div class="empty"><h3>Nothing to show yet</h3></div></div>`);
  // On a television each row starts with its first title and gets the rest as it comes near (tv-rows.js).
  const near = tvMode();
  mount(view(), html`${hero(data.hero)}<div class="rows" ${data.hero ? '' : raw('style="padding-top:40px"')}>${rows.map(full => {
    const r = near ? { ...full, items: full.items.slice(0, 1) } : full;
    return r.style === 'themed' ? themedRow(r) : row(r);
  })}</div>`);
  if (near) nearRows($$('.rows > .row'), rows.map(r => () => r.items.map((x, n) => (n ? r.style === 'themed' ? themedCard(x) : cardFor(x, r.style, n) : null)).filter(Boolean)));
  document.body.classList.add('home-page');
  onCleanup(() => document.body.classList.remove('home-page'));
  // A television gets the banner as a still picture and leaves it there. The tint re-downloads the
  // artwork to read its colour off a canvas; the rotation redraws the whole of Home every minute,
  // which on a TV is a visible stutter and throws away wherever the remote had got to. Neither is
  // worth what it costs there, and the trailer behind it cost more than both (see extras.js).
  if (data.hero && !tvMode()) tintFromPicture(document.querySelector('.hero')?.dataset.art);
  // Netflix's phone billboard is a still card, like the app's, so no trailer runs behind it.
  // HBO's phone keeps its own banner and its trailer — that is why this asks for the billboard
  // rather than for the phone look.
  if (!nfxBillboard() && !tvMode()) startHomeTrailer(data.hero);
  if (data.hero && !tvMode()) rotateBanner(data.hero);
}

// The banner moves to another random title (from the libraries chosen in Settings › Home screen)
// on a timer, with that title's trailer. It waits while you're scrolled away from it, in another
// tab, in a dialog or watching something.
function rotateBanner(first) {
  const every = Number(state.prefs?.home_banner_interval ?? 60);
  if (!every) return;
  // Says plainly that the banner is on a timer, so a test can see it rather than wait a minute to find
  // out. Cleared when the page goes.
  document.documentElement.dataset.bannerRotating = '1';
  onCleanup(() => delete document.documentElement.dataset.bannerRotating);
  const shown = [first.id];
  let elapsed = 0, busy = false, inView = true;
  const el = () => document.querySelector('.hero');
  const io = new IntersectionObserver(([e]) => { inView = e.intersectionRatio > 0.35; }, { threshold: [0, 0.35] });
  io.observe(el());
  const tick = setInterval(async () => {
    if (busy || !inView || document.hidden || document.querySelector('.modal-back, #player-root .player')) return;
    if (++elapsed < every) return;
    elapsed = 0; busy = true;
    try {
      const { hero: next } = await api.get(`/api/home/banner?exclude=${shown.slice(-50).join(',')}`);
      const cur = el();
      if (!next || !cur || next.id === shown[shown.length - 1]) return;
      shown.push(next.id);
      stopHomeTrailer(550);                             // its sound fades out with the picture
      cur.classList.add('swapping');                    // fade out, swap, fade in
      await new Promise(r => setTimeout(r, 600));
      if (!cur.isConnected) return;
      const tmp = document.createElement('div');
      mount(tmp, hero(next));
      cur.replaceChildren(...tmp.firstElementChild.childNodes);
      cur.dataset.art = tmp.firstElementChild.dataset.art;
      cur.classList.remove('trailer-on');
      tintFromPicture(cur.dataset.art);
      requestAnimationFrame(() => cur.classList.remove('swapping'));
      if (!nfxBillboard()) startHomeTrailer(next);
    } catch { /* try again next time */ } finally { busy = false; }
  }, 1000);
  onCleanup(() => { clearInterval(tick); io.disconnect(); });
}

// The phone billboard's My List button
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-hero-list]');
  if (!b) return;
  e.preventDefault();
  const id = Number(b.dataset.heroList), on = !b.classList.contains('on');
  try {
    await api.post(`/api/items/${id}/watchlist`, { on });
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    mount(b, html`${icon(on ? 'check' : 'plus')}<span>My List</span>`);
    toast(on ? 'Added to My List' : 'Removed from My List');
  } catch (ex) { toast(ex.message, 'error'); }
});

// A long press on a Continue Watching poster (phones, Netflix): details, start again, My List, mark as watched.
function wireNfxPress() {
  let timer = 0, until = 0, card = null;
  document.addEventListener('pointerdown', (e) => {
    card = nfx() ? e.target.closest('.nfx-cw') : null;
    if (!card) return;
    timer = setTimeout(() => {
      until = Date.now() + 700;            // lifting the finger must not play the title or close the menu again
      navigator.vibrate?.(10);
      nfxCardMenu(card, Number(card.dataset.id));
    }, 500);
  });
  const stop = () => clearTimeout(timer);
  ['pointerup', 'pointercancel', 'pointerleave', 'pointermove'].forEach(t => document.addEventListener(t, stop));
  document.addEventListener('click', (e) => { if (Date.now() < until) { e.preventDefault(); e.stopPropagation(); } }, true);
  document.addEventListener('contextmenu', (e) => {
    const c = nfx() ? e.target.closest('.nfx-cw') : null;
    if (!c) return;
    e.preventDefault();
    nfxCardMenu(c, Number(c.dataset.id));
  });
}
wireNfxPress();

async function nfxCardMenu(b, id) {
  {
  let d;
  try { d = await api.get(`/api/items/${id}`); } catch (ex) { return toast(ex.message, 'error'); }
  const listId = d.kind === 'episode' ? d.show_id : d.id;
  const inList = d.kind === 'episode' ? null : d.in_watchlist;
  popMenu(b, [
    { heading: d.kind === 'episode' ? `${d.show_title || ''} · S${d.season}:E${d.index ?? '?'}` : d.title },
    { label: d.kind === 'episode' ? 'Episodes & info' : 'Details & info', action: () => { location.hash = itemHref(d); } },
    ...(d.kind === 'book' ? [] : [{ label: 'Play from the beginning', action: () => { location.hash = `#/play/${d.id}?restart=1`; } }]),
    ...(inList === null ? [] : [{ label: inList ? 'Remove from My List' : 'Add to My List', action: async () => {
      await api.post(`/api/items/${listId}/watchlist`, { on: !inList });
      toast(inList ? 'Removed from My List' : 'Added to My List');
    } }]),
    { label: 'Mark as watched (remove from row)', action: async () => {
      await api.post(`/api/items/${d.id}/watched`, { watched: true });
      refreshView();
    } },
    ...(state.user?.is_admin ? [{ sep: true }, ...adminItemMenu(d)] : []),
  ]);
  }
}

// ---------------------------------------------------------------- live tv
/** A Live TV library: the channels the tuners and playlists found, in the provider's own order. */
/** "20:30 - 21:30" in the viewer's own clock. Broadcast times are UTC; this is the only place that
 *  reliably knows what the viewer's clock says, so the conversion belongs here rather than on the server. */
function slot(p) {
  const t = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return `${t(p.start)} - ${t(p.stop)}`;
}

/** How far through a programme we are, 0 to 1 — the line under the artwork. */
function through(p, at) {
  const span = p.stop - p.start;
  return span > 0 ? Math.max(0, Math.min(1, (at - p.start) / span)) : 0;
}

let tvGroup = '';           // which kind of channel is being looked at: still that one when you come back from watching

async function liveTvLibrary(lib) {
  const [{ channels }, guide] = await Promise.all([
    api.get('/api/livetv/channels'),
    // The guide is a nicety: a tuner that has never been watched has none yet, and the page is no
    // worse than it was before it existed. So a failure here must not take the channel list with it.
    api.get('/api/livetv/epg/now').catch(() => ({ at: Date.now() / 1000, channels: {} })),
  ]);
  const groups = [...new Set(channels.map(c => c.provider || c.source))];
  mount(view(), html`<div class="page">
    <div class="page-head"><div><div class="page-sub">Live TV</div><h1 class="page-title">${lib.name}</h1></div>
      <a class="btn" href="#/guide">${icon('rows')}What's on</a></div>
    ${channels.length ? html`
      ${groups.length > 1 ? html`<div class="tv-groups">${['', ...groups].map(g => html`<button type="button" class="pill${g === tvGroup ? ' accent' : ''}" data-tvg="${g}" aria-pressed="${g === tvGroup}">${g || 'All'}</button>`)}</div>` : ''}
      <div class="tv-grid">${channels.map(c => {
        const on = guide.channels?.[c.id]?.now;
        const after = guide.channels?.[c.id]?.next;
        return html`<button type="button" class="tv-card" data-ch="${c.id}" data-of="${c.provider || c.source}"
            title="${on ? `${on.title} · ${slot(on)}${after ? `\nNext: ${after.title}` : ''}` : c.name}">
          <div class="tv-card-art"><img src="/api/livetv/channels/${c.id}/logo" alt="" loading="lazy">
            ${c.number != null ? html`<span class="tv-card-no">${c.number}</span>` : ''}${c.back ? backMark(c.back) : ''}
            ${on ? html`<span class="tv-prog"><i style="width:${(through(on, guide.at) * 100).toFixed(1)}%"></i></span>` : ''}</div>
          <div class="tv-card-name">${c.name}</div>
          <div class="tv-card-sub">${on ? on.title : [c.provider || c.source, c.kind === 'radio' ? 'Radio' : '']
            .filter((x, i, all) => x && all.indexOf(x) === i).join(' · ')}</div>
          ${on ? html`<div class="tv-card-when">${slot(on)}</div>` : ''}
        </button>`;
      })}</div>
      ${state.user?.is_admin ? html`<p class="lead" style="margin-top:28px">Channels are found and arranged in
        <a href="#/settings/livetv">Settings › Live TV</a>.</p>` : ''}`
      : html`<div class="empty"><h3>No channels yet</h3>
        <p>${state.user?.is_admin
          ? html`Plug in a USB tuner — LENTA finds it by itself and scans it — or add a playlist in <a href="#/settings/livetv">Settings › Live TV</a>.`
          : 'An administrator hasn\'t set up any channels yet.'}</p></div>`}
  </div>`);
  const narrow = () => {
    if (!groups.includes(tvGroup) || groups.length < 2) tvGroup = '';
    $$('[data-ch]').forEach(card => { card.hidden = !!tvGroup && card.dataset.of !== tvGroup; });
    $$('[data-tvg]').forEach(b => { b.classList.toggle('accent', b.dataset.tvg === tvGroup); b.setAttribute('aria-pressed', String(b.dataset.tvg === tvGroup)); });
  };
  $$('[data-tvg]').forEach(b => b.addEventListener('click', () => { tvGroup = b.dataset.tvg; narrow(); }));
  narrow();
  // One tuner input per channel, so a channel can take a few seconds to come on: say so rather than
  // leaving a card that looks ignored.
  $$('[data-ch]').forEach(card => card.addEventListener('click', () => {
    location.hash = `#/play/live/${card.dataset.ch}`;
  }));
}

// ---------------------------------------------------------------- library
const SORTS = {
  video: [['added', 'Recently added'], ['title', 'Title'], ['year', 'Year'], ['rating', 'Rating'], ['release', 'Release date'], ['random', 'Shuffle']],
  music: [['added', 'Recently added'], ['title', 'Album'], ['year', 'Year']],
  books: [['added', 'Recently added'], ['title', 'Series and title'], ['year', 'Year'], ['random', 'Shuffle']],
  photos: [['release', 'Newest first'], ['title', 'Name'], ['added', 'Recently added']],
};

// Library sizes for the slider, 1 (small, many per row) to 7 (large, few per row): minimum card width.


// On phones the slider picks whole columns instead (smallest setting = most per row).
const PHONE_COLS = { poster: [4, 3, 3, 3, 2, 2, 1], landscape: [3, 2, 2, 2, 1, 1, 1], square: [4, 3, 3, 2, 2, 2, 1] };
const gridVars = (style, z) => `--cw:${ZOOM[style][z - 1]}px;--cols:${PHONE_COLS[style][z - 1]}`;

// The size of the pictures. A television keeps its own, on itself (1.35.1): the same account on a phone or a computer
// has its own slider, and one is looked at from three metres and the other from half of one. Until it is moved there,
// a television shows the size the account has.
const TV_ZOOM = 'lenta.tvPictureSize';
function pictureSize() {
  let own = null;
  if (tvMode()) try { own = localStorage.getItem(TV_ZOOM); } catch { /* no storage: the account's */ }
  return Math.min(7, Math.max(1, Number(own || state.prefs?.library_zoom || 4)));
}
function savePictureSize(z) {
  if (!tvMode()) return savePref({ library_zoom: String(z) });
  try { localStorage.setItem(TV_ZOOM, String(z)); } catch { /* for this visit only */ }
}

/** Lay a grid of pictures out at one size. The engines of 2017 and 2018 have no grid: there the pictures got one fixed
 *  width when LENTA was built and no slider could change it, so their width is worked out here. */
function setPictureSize(grid, style, z) {
  grid.setAttribute('style', gridVars(style, z));
  if (!document.documentElement.classList.contains('no-grid')) return;
  let css = document.getElementById('lenta-sizes');
  if (!css) { css = document.createElement('style'); css.id = 'lenta-sizes'; document.head.appendChild(css); }
  css.textContent = '';
  const probe = document.createElement('div');
  grid.appendChild(probe);
  const gap = parseFloat(getComputedStyle(probe).marginRight) || 0;
  grid.removeChild(probe);
  const wide = grid.clientWidth + gap, n = Math.max(1, Math.floor(wide / (ZOOM[style][z - 1] + gap) + 0.05));      // a few pixels short of one more is one more
  const w = Math.floor((wide / n - gap) * 100) / 100 - 0.05;
  css.textContent = `#${grid.id}.zoomable { margin-right: -${gap}px; } #${grid.id}.zoomable > * { flex: 0 0 ${w}px !important; width: ${w}px !important; max-width: none !important; }`;
}

async function savePref(values) {
  try {
    const r = await api.put('/api/me/prefs', values);
    state.prefs = r.prefs;
  } catch (ex) { toast(ex.message, 'error'); }
}

function factsLine(i) {
  return [i.year, i.kind === 'show' ? (i.child_count ? `${i.child_count} season${i.child_count === 1 ? '' : 's'}` : '')
    : (i.runtime ? fmtRuntime(i.runtime) : ''), i.certification, i.rating ? `★ ${i.rating.toFixed(1)}` : '']
    .filter(Boolean).join(' · ');
}

// Detail view: a picture, the facts and the start of the description for each title.
function detailRow(i, group) {
  if (group === 'books') return bookRow(i);
  const href = itemHref(i);
  const art = group === 'music' ? i.poster : (wideArt() ? (i.backdrop || i.thumb || i.poster) : (i.poster || i.thumb));
  const watched = i.progress?.completed || (i.kind === 'show' && i.unwatched === 0 && i.child_count);
  return html`<article class="drow ${wideArt() && group !== 'music' ? 'wide' : ''}${group === 'music' ? ' square' : ''}">
    <a class="dthumb" href="${href}">${art ? html`<img loading="lazy" src="${img(art, 342)}" alt="">` : genPoster(i)}
      ${i.progress && !i.progress.completed && i.progress.duration ? html`<span class="progress"><i style="width:${Math.min(100, i.progress.position / i.progress.duration * 100).toFixed(1)}%"></i></span>` : ''}</a>
    <div class="dinfo">
      <a class="dt" href="${href}">${i.title}</a>
      <div class="dmeta">${group === 'music' ? [i.artist, i.year].filter(Boolean).join(' · ') : factsLine(i)}${watched ? html` · <span class="good">Watched</span>` : ''}</div>
      ${(i.genres || []).length ? html`<div class="dgen">${i.genres.slice(0, 4).join(', ')}</div>` : ''}
      ${i.overview ? html`<p class="dover">${i.overview}</p>` : ''}
    </div>
    ${i.kind === 'movie' ? html`<a class="hc-btn play dplay" href="#/play/${i.id}" title="Play" aria-label="Play ${i.title}">${icon('play')}</a>` : ''}
  </article>`;
}

// Table view: one line per title; click a column heading to sort by it.
function tableHead(group, sort) {
  const cols = group === 'books'
    ? [['title', 'Book'], [null, 'Author'], [null, 'Series'], [null, 'Length'], ['year', 'Year'], ['added', 'Added']]
    : group === 'music'
    ? [['title', 'Album'], [null, 'Artist'], ['year', 'Year'], [null, 'Genre'], ['added', 'Added']]
    : [['title', 'Title'], ['year', 'Year'], [null, 'Length'], [null, 'Rated'], ['rating', 'Rating'], [null, 'Genres'], ['added', 'Added']];
  return cols.map(([key, label]) => html`<th ${key ? raw(`data-sort-by="${key}" class="sortable${key === sort ? ' on' : ''}"`) : ''}>${label}${key === sort ? ' ▾' : ''}</th>`);
}
function tableRow(i, group) {
  const href = itemHref(i);
  const thumb = group === 'music' || group === 'books' ? i.poster : (i.poster || i.thumb || i.backdrop);
  const added = i.added_at ? new Date(i.added_at * 1000).toLocaleDateString() : '';
  const name = html`<td><a class="tt" href="${href}">${thumb ? html`<img loading="lazy" src="${img(thumb, 92)}" alt="">` : html`<span class="noimg"></span>`}<span>${i.title}</span></a></td>`;
  if (group === 'books') {
    return html`<tr>${name}<td>${i.artist || ''}</td><td>${i.series ? `${i.series}${i.series_index ? ` #${i.series_index}` : ''}` : ''}</td>
      <td>${i.runtime ? fmtRuntime(i.runtime) : ''}</td><td>${i.year || ''}</td><td>${added}</td></tr>`;
  }
  if (group === 'music') {
    return html`<tr>${name}<td>${i.artist || ''}</td><td>${i.year || ''}</td><td>${(i.genres || []).join(', ')}</td><td>${added}</td></tr>`;
  }
  const length = i.kind === 'show' ? (i.child_count ? `${i.child_count} season${i.child_count === 1 ? '' : 's'}` : '') : (i.runtime ? fmtRuntime(i.runtime) : '');
  return html`<tr>${name}<td>${i.year || ''}</td><td>${length}</td><td>${i.certification || ''}</td>
    <td>${i.rating ? i.rating.toFixed(1) : ''}</td><td class="tg">${(i.genres || []).slice(0, 3).join(', ')}</td><td>${added}</td></tr>`;
}

// How many titles each library view had on screen, so a redraw can come back the same height rather
// than starting again from the first page. Keyed by the library and its filters, because changing a
// filter is a different list and must start at the top. SHOWN_MAX is the server's own ceiling on one
// request (`limit=Query(60, le=500)`): past that the redraw asks for 500 and `refreshView` walks the
// rest, which is the old behaviour and only for someone scrolled past five hundred titles.
const shown = new Map();
const SHOWN_MAX = 500;

/** The years and "added in the last N days" a library link asked for (1.26.4), checked the way the
 *  server checks them: whole numbers, years 1870–2100 with the first not after the second, days 1–36500.
 *  What fails is left out, so a link that is wrong shows more, never an error page. */
function linkNarrowing(q) {
  const whole = (k, lo, hi) => {
    const t = (q.get(k) || '').trim();
    if (!/^\d{1,5}$/.test(t)) return null;
    const n = Number(t);
    return n >= lo && n <= hi ? n : null;
  };
  let from = whole('year_from', 1870, 2100), to = whole('year_to', 1870, 2100);
  if (from !== null && to !== null && from > to) { from = null; to = null; }
  const days = whole('added_days', 1, 36500);
  const params = [];
  if (from !== null) params.push(['year_from', String(from)]);
  if (to !== null) params.push(['year_to', String(to)]);
  if (days !== null) params.push(['added_days', String(days)]);
  const parts = [];
  if (from !== null && to !== null) parts.push(from === to ? `${from}` : `${from}–${to}`);
  else if (from !== null) parts.push(`from ${from}`);
  else if (to !== null) parts.push(`up to ${to}`);
  if (days !== null) parts.push(days === 1 ? 'added in the last day' : `added in the last ${days} days`);
  return {
    params, label: parts.join(' · '), key: params.map(p => p.join('=')).join('&'),
    // The same link without the narrowing, so "Show all" keeps the sort, genre and watch filter.
    rest(src) {
      const p = new URLSearchParams(src);
      ['year_from', 'year_to', 'added_days'].forEach(k => p.delete(k));
      return p.toString() ? `?${p}` : '';
    },
  };
}

let fromStart = false;      // the place to come back to is past the end of what the library has now

async function library(id, q) {
  const lib = state.libraries.find(l => l.id === id);
  if (!lib) throw new Error('That library does not exist or is not shared with you.');
  if (lib.kind === 'livetv') return liveTvLibrary(lib);
  const group = lib.kind === 'music' ? 'music' : lib.kind === 'audiobooks' ? 'books' : lib.kind === 'photos' ? 'photos' : 'video';
  const sort = q.get('sort') || (group === 'photos' ? 'release' : 'added');
  const filter = q.get('filter') || '';
  const genre = q.get('genre') || '';
  // 1.26.4 — narrowing a link can ask for (Jarvis: "the 1980s", "added in the last month"). Only a value
  // the server would accept is passed on; anything else is ignored, so a bad link shows the library.
  const narrow = linkNarrowing(q);
  const style = lib.kind === 'music' || lib.kind === 'audiobooks' ? 'square' : lib.kind === 'photos' ? 'landscape' : (wideArt() && !nfx() ? 'landscape' : 'poster');
  const mode = group === 'photos' ? 'grid' : (state.prefs?.library_view || 'grid');
  const zoom = pictureSize();
  const render = (items) => items.map(i => mode === 'detail' ? detailRow(i, group) : mode === 'table' ? tableRow(i, group)
    : style === 'poster' ? posterCard(i, { captioned: true }) : cardFor(i, style));
  // How much of this library was on screen last time it was drawn. Saving an edit redraws the page
  // (that is how the change shows), and a redraw used to start again from the first 60 titles — so a
  // deep scroll position landed on a page that was no longer tall enough to hold it, and `refreshView`
  // had to walk back down sixty at a time, scrolling to drive each load. That is the scrollbar
  // wandering about for seconds after Save. Asking for what was showing makes the page come back the
  // same height, and the restore is then a single jump.
  const viewKey = `${id}|${sort}|${filter}|${genre}|${q.get('q') || ''}|${narrow.key}`;
  const PAGE = 60;
  // A television draws only the part of the library that is near the screen (tv-rows.js), so coming back to
  // the eight-hundredth film asks for the films around it and nothing else.
  const tvGrid = mode === 'grid' && tvMode();
  const at = tvGrid && !fromStart ? placeHint()?.at || 0 : 0;
  fromStart = false;
  const base = Math.max(0, (Math.floor(at / PAGE) - 1) * PAGE);
  const want = tvGrid ? (at ? PAGE * 3 : PAGE) : restoringScroll() ? Math.min(SHOWN_MAX, Math.max(PAGE, shown.get(viewKey) || PAGE)) : PAGE;
  const params = new URLSearchParams({ sort, limit: want });
  const pageParams = new URLSearchParams({ sort, limit: PAGE });
  if (filter) { params.set('filter', filter); pageParams.set('filter', filter); }
  if (genre) { params.set('genre', genre); pageParams.set('genre', genre); }
  for (const [k, v] of narrow.params) { params.set(k, v); pageParams.set(k, v); }
  // Three at once, not one after another — the tiles must not make the grid wait (see the Speed note
  // in CLAUDE.md). The tile row answers with nothing at all unless an administrator has switched it on
  // for this library, so this costs an empty round trip and no decision on the client's part.
  const [first, genres, tiles] = await Promise.all([
    api.get(`/api/libraries/${id}/items?${params}&offset=${base}`),
    group === 'photos' ? Promise.resolve([]) : api.get(`/api/libraries/${id}/genres`),
    group === 'photos' ? Promise.resolve({ genres: [] })
      : api.get(`/api/libraries/${id}/genre-tiles`).catch(() => ({ genres: [] })),
  ]);
  // The library is shorter than it was when this place in it was left: from the start, then.
  if (tvGrid && !first.items.length && first.total) { fromStart = true; return library(id, q); }
  const noun = { movies: 'movie', shows: 'show', music: 'album', audiobooks: 'book', photos: 'album' }[lib.kind];
  mount(view(), html`<div class="page">
    <div class="page-head">
      <div><h1 class="page-title">${lib.name}</h1>
        <div class="page-sub">${first.total} ${noun}${first.total === 1 ? '' : 's'}${genre ? ` in ${genre}` : ''}${narrow.label
          ? html` · <span class="narrowed" id="narrowed">${narrow.label}</span> <a class="narrowed-clear" id="narrowed-clear" href="#/library/${id}${narrow.rest(q)}">Show all</a>` : ''}</div></div>
      <div class="toolbar">
        ${genres.length ? html`<select class="input" id="genre" aria-label="Genre"><option value="">All genres</option>
          ${genres.map(g => html`<option value="${g.name}" ${g.name === genre ? raw('selected') : ''}>${g.name}</option>`)}</select>` : ''}
        ${group === 'video' || group === 'books' ? html`<select class="input" id="filter" aria-label="${group === 'books' ? 'Listening status' : 'Watch status'}">
          ${(group === 'books' ? [['', 'Everything'], ['unwatched', 'Not started'], ['in_progress', 'Listening'], ['watched', 'Finished']]
            : [['', 'Everything'], ['unwatched', 'Unwatched'], ['in_progress', 'In progress'], ['watched', 'Watched']]).map(([v, l]) =>
            html`<option value="${v}" ${v === filter ? raw('selected') : ''}>${l}</option>`)}</select>` : ''}
        <select class="input" id="sort" aria-label="Sort">${SORTS[group].map(([v, l]) =>
          html`<option value="${v}" ${v === sort ? raw('selected') : ''}>${l}</option>`)}</select>
        <div class="lib-view">
          ${mode === 'grid' ? html`<input type="range" class="zoom" id="zoom" min="1" max="7" step="1" value="${zoom}"
            aria-label="Size of the pictures" title="Bigger or smaller pictures (fewer or more per row)">` : ''}
          ${group !== 'photos' ? html`<button class="view-btn" id="view-btn" aria-label="Change the view" title="Grid, detail or table view">
            ${icon(mode === 'table' ? 'rows' : mode === 'detail' ? 'text' : 'grid')}${icon('chevron')}</button>` : ''}
          ${state.user.is_admin ? html`<button class="view-btn" id="lib-menu-btn" aria-label="Library options" title="Scan, edit or change the type of this library">${icon('dots')}</button>` : ''}
        </div>
      </div>
    </div>
    ${genre || filter || q.get('q') || narrow.label ? '' : genreRow(tiles.genres, id)}
    ${first.total ? '' : html`<div class="empty"><h3>Nothing here${filter || genre || narrow.label ? ' with these filters' : ' yet'}</h3>
      <p>${filter || genre || narrow.label ? 'Try a different filter.' : 'Files appear as soon as the library scan reads them.'}</p></div>`}
    ${mode === 'table' ? html`<div class="table-wrap"><table class="table ltable"><thead><tr>${tableHead(group, sort)}</tr></thead>
        <tbody id="grid">${render(first.items)}</tbody></table></div>`
      : mode === 'detail' ? html`<div class="dlist" id="grid">${render(first.items)}</div>`
      : html`<div class="grid ${style} zoomable" id="grid" style="${gridVars(style, zoom)}">${tvGrid ? '' : render(first.items)}</div>`}
    <div class="sentinel" id="sentinel"></div>
  </div>`);
  const update = (key, value) => {
    const p = new URLSearchParams(q);
    value ? p.set(key, value) : p.delete(key);
    location.hash = `#/library/${id}${p.toString() ? '?' + p : ''}`;
  };
  $('#sort').addEventListener('change', e => update('sort', e.target.value));
  $('#filter')?.addEventListener('change', e => update('filter', e.target.value));
  $('#genre')?.addEventListener('change', e => update('genre', e.target.value));
  // Size slider (Plex style): changes at once, remembered for you.
  let saveZoom = 0;
  $('#zoom')?.addEventListener('input', (e) => {
    const z = Number(e.target.value);
    setPictureSize($('#grid'), style, z);
    clearTimeout(saveZoom);
    saveZoom = setTimeout(() => savePictureSize(z), 400);
  });
  $('#view-btn')?.addEventListener('click', (e) => popMenu(e.currentTarget, [['grid', 'Grid view'], ['detail', 'Detail view'], ['table', 'Table view']]
    .map(([v, l]) => ({ label: `${l}${v === mode ? '  ✓' : ''}`, action: async () => { if (v !== mode) { await savePref({ library_view: v }); refreshView(); } } }))));
  $$('[data-sort-by]').forEach(th => th.addEventListener('click', () => update('sort', th.dataset.sortBy)));
  $('#lib-menu-btn')?.addEventListener('click', (e) => libraryMenu(e.currentTarget, lib, { move: (dir) => moveLibrary(lib.id, dir) }));

  if (tvGrid) {
    const near = nearGrid({ grid: $('#grid'), total: first.total, base, items: first.items, start: at, draw: render,
      fit: () => setPictureSize($('#grid'), style, Number($('#zoom')?.value || zoom)),
      page: (o) => api.get(`/api/libraries/${id}/items?${pageParams}&offset=${o}`).then(r => r.items) });
    $('#zoom')?.addEventListener('input', near.again);
    return;
  }
  let offset = first.items.length, loading = false;
  shown.set(viewKey, offset);
  const grid = $('#grid');
  const io = new IntersectionObserver(async (entries) => {
    if (!entries[0].isIntersecting || loading || offset >= first.total) return;
    loading = true;
    const more = await api.get(`/api/libraries/${id}/items?${pageParams}&offset=${offset}`);
    offset += more.items.length;
    shown.set(viewKey, offset);
    grid.insertAdjacentHTML('beforeend', render(more.items).map(x => x.s).join(''));
    loading = false;
    if (!more.items.length) io.disconnect();
  }, { rootMargin: '800px' });
  io.observe($('#sentinel'));
}

// ---------------------------------------------------------------- details
async function item(id, q) {
  const d = await api.get(`/api/items/${id}`);
  if (d.kind === 'episode' && d.show_id) { location.replace(`#/item/${d.show_id}?season=${d.season}&episode=${d.id}`); return; }
  if (d.kind === 'track' && d.parent) { location.replace(`#/item/${d.parent.id}`); return; }
  if (d.kind === 'photo' && d.parent) { location.replace(`#/item/${d.parent.id}?photo=${d.id}`); return; }
  if (d.kind === 'album') return albumDetail(d);
  if (d.kind === 'book') return bookDetail(d, q);
  if (d.kind === 'photoalbum') return photoAlbumDetail(d, q);
  return videoDetail(d, q);
}

function techLine(f) {
  if (!f) return '';
  const a = f.audio[0];
  const subs = [...new Set(f.subtitles.map(s => lang(s.language)))];
  const bits = [
    [f.resolution, (f.video_codec || '').toUpperCase() + (f.hdr ? ' · HDR' : '')],
    a ? ['Audio', `${f.audio.map(x => lang(x.language)).filter((v, i, s) => s.indexOf(v) === i).join(', ')} · ${channels(a.channels)} ${(a.codec || '').toUpperCase()}`] : null,
    subs.length ? ['Subtitles', subs.join(', ')] : null,
    ['File', `${(f.container || '').toUpperCase()} · ${fmtBytes(f.size)}`],
  ].filter(Boolean);
  return html`<div class="tech">${bits.map(([k, v]) => html`<span><b>${k}</b> ${v}</span>`)}</div>`;
}

function detailChips(d, file) {
  const chips = [];
  if (d.year) chips.push(html`<span class="chip-g">${d.year}</span>`);
  if (d.certification) chips.push(html`<span class="chip-g">${d.certification}</span>`);
  if (d.extra?.edition) chips.push(html`<span class="chip-g score">${d.extra.edition}</span>`);
  if (d.kind === 'show' && d.seasons) {
    const n = d.seasons.filter(s => s.season !== 0).length;
    chips.push(html`<span class="chip-g">${n} season${n === 1 ? '' : 's'}</span>`);
  } else if (d.runtime) chips.push(html`<span class="chip-g">${fmtRuntime(d.runtime)}</span>`);
  if (d.rating) chips.push(html`<span class="chip-g score" title="TMDB rating">★ ${d.rating.toFixed(1)}</span>`);
  if (file?.resolution) chips.push(html`<span class="chip-g">${file.resolution}${file.hdr ? ' · HDR' : ''}</span>`);
  if (d.progress?.completed) chips.push(html`<span class="chip-g good">Watched</span>`);
  if (d.kind === 'show' && d.unwatched) chips.push(html`<span class="chip-g score">${d.unwatched} unwatched</span>`);
  for (const g of (d.genres || []).slice(0, 4))
    chips.push(html`<a class="chip-g" href="#/library/${d.library_id}?genre=${encodeURIComponent(g)}">${g}</a>`);
  return html`<div class="chips">${chips}</div>`;
}

// ---- About panel: TMDB facts at once, then Wikipedia / OMDb / collection from /about
const money = (n) => n ? new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 1 }).format(n) : '';
const longDate = (s) => {
  if (!s) return '';
  const dt = new Date(`${s}T00:00:00`);
  return isNaN(dt) ? s : dt.toLocaleDateString(undefined, { year: 'numeric', month: 'long', day: 'numeric' });
};
const personLinks = (names) => (names || []).length
  ? html`${names.map((n, i) => html`${i ? ', ' : ''}<a href="#/person?name=${encodeURIComponent(n)}">${n}</a>`)}` : '';

const regionName = (c) => {
  if (!/^[A-Z]{2}$/.test(c)) return c;
  try { return new Intl.DisplayNames(['en'], { type: 'region' }).of(c) || c; } catch { return c; }
};

function aboutFacts(d, ex, people, isShow) {
  const langs = (ex.languages || []).filter(l => l !== ex.original_language);
  const counts = isShow && ex.seasons_count
    ? `${ex.seasons_count} season${ex.seasons_count === 1 ? '' : 's'}${ex.episodes_count ? ` · ${ex.episodes_count} episodes` : ''}` : '';
  return [
    [isShow ? 'Created by' : 'Directed by', personLinks(people)],
    ['Written by', personLinks(ex.writers)],
    ['Producers', personLinks(ex.producers)],
    ['Music', personLinks(ex.composer)],
    ['Cinematography', personLinks(ex.cinematography)],
    ['Editing', personLinks(ex.editors)],
    [isShow ? 'Network' : 'Studio', (ex.studios || []).join(', ')],
    ['Production', isShow ? (ex.companies || []).join(', ') : ''],
    ['Country', (ex.countries || []).map(regionName).join(', ')],
    ['Language', ex.original_language ? `${ex.original_language}${langs.length ? ` (also ${langs.join(', ')})` : ''}` : ''],
    ['Status', isShow ? [ex.status, ex.show_type && ex.show_type !== 'Scripted' ? ex.show_type : ''].filter(Boolean).join(' · ') : ''],
    ['Episodes', counts],
    ['Original title', d.original_title && d.original_title !== d.title ? d.original_title : ''],
    [isShow ? 'First aired' : 'Released', longDate(d.release_date)],
    ['Last aired', isShow && ex.status !== 'Returning Series' ? longDate(ex.last_air) : ''],
    ['Next episode', isShow ? longDate(ex.next_air) : ''],
    ['Budget', money(ex.budget)],
    ['Box office', money(ex.revenue)],
  ].filter(([, v]) => v);
}

const aboutBody = (facts) => facts.length ? html`<dl class="facts">${facts.map(([k, v]) => html`<dt>${k}</dt><dd>${v}</dd>`)}</dl>` : '';
const keywordChips = (ex) => ex.keywords?.length ? html`<div class="keywords">${ex.keywords.map(k => html`<span>${k}</span>`)}</div>` : '';

function ratingBadge(source, value, cls, title) {
  return html`<span class="rating ${cls}" title="${title || source}"><b>${source}</b>${value}</span>`;
}

function externalLinks(d, ex, wiki) {
  const links = [];
  if (ex.imdb_id) links.push(['IMDb', `https://www.imdb.com/title/${ex.imdb_id}/`]);
  if (d.tmdb_id) links.push(['TMDB', `https://www.themoviedb.org/${d.tmdb_kind === 'tv' ? 'tv' : 'movie'}/${d.tmdb_id}`]);
  if (wiki?.url) links.push(['Wikipedia', wiki.url]);
  if (ex.homepage) links.push(['Official site', ex.homepage]);
  // TMDB's `homepage` and Wikipedia's URL are other people's fields: http(s) only (see safeUrl).
  return links.filter(([, u]) => safeUrl(u))
    .map(([n, u]) => html`<a href="${safeUrl(u)}" target="_blank" rel="noopener noreferrer">${n} ${icon('external')}</a>`);
}

async function loadAbout(d, ex) {
  let a;
  try { a = await api.get(`/api/items/${d.id}/about`); } catch { return; }
  const box = $('#about-ratings');
  if (!box || !box.isConnected) return;
  if (a.details) {                       // fetched just now for a title the background refresh hadn't reached
    Object.assign(ex, a.details);
    const isShow = d.kind === 'show';
    mount($('#about-facts'), aboutBody(aboutFacts(d, ex, isShow ? ex.creators : ex.directors, isShow)));
    mount($('#about-keywords'), keywordChips(ex));
    mount($('#about-links'), externalLinks(d, ex, null));
  }
  const o = a.omdb;
  if (o) {
    const badges = [];
    if (o.imdb_rating && !ex.imdb_rating) badges.push(ratingBadge('IMDb', o.imdb_rating, 'imdb', o.imdb_votes ? `IMDb · ${o.imdb_votes.toLocaleString()} votes` : 'IMDb'));
    if (o.rotten_tomatoes) badges.push(ratingBadge('Rotten Tomatoes', o.rotten_tomatoes, `rt ${parseInt(o.rotten_tomatoes, 10) >= 60 ? 'fresh' : 'rotten'}`, 'Rotten Tomatoes (critics)'));
    if (o.metacritic) badges.push(ratingBadge('Metacritic', o.metacritic.replace('/100', ''), 'mc', 'Metacritic'));
    box.insertAdjacentHTML('beforeend', badges.map(String).join(''));
    if (o.awards) mount($('#about-awards'), html`<p class="awards">${icon('award')}${o.awards}</p>`);
    if (o.box_office && !ex.revenue && d.kind === 'movie') {
      const dl = view().querySelector('.d-info .facts');
      dl?.insertAdjacentHTML('beforeend', String(html`<dt>Box office</dt><dd>${o.box_office} <span style="opacity:.6">(US)</span></dd>`));
    }
  }
  if (a.wiki) {
    mount($('#about-wiki'), html`<blockquote class="wiki">
      <p class="clamp-5" title="Show all">${a.wiki.extract}</p>
      <footer>From Wikipedia${a.wiki.lang !== 'en' ? ` (${a.wiki.lang})` : ''} · <a href="${safeUrl(a.wiki.url)}" target="_blank" rel="noopener noreferrer">Read the article</a> · CC BY-SA</footer></blockquote>`);
    const p = $('#about-wiki p');
    p.addEventListener('click', () => p.classList.toggle('clamp-5'));
    mount($('#about-links'), externalLinks(d, ex, a.wiki));
  }
  if (a.collection?.items?.length) {
    mount($('#about-collection'), html`<div style="margin-top:34px">${row({ title: `Part of ${a.collection.name}`, items: a.collection.items })}</div>`);
  } else if (a.collection) {
    mount($('#about-collection'), html`<p class="coll-note">Part of ${a.collection.name}</p>`);
  }
}

function videoDetail(d, q) {
  const art = d.backdrop || d.thumb;
  const file = d.files?.find(f => f.id === d.chosen?.file_id) || d.files?.[0];
  const play = d.play;
  const isShow = d.kind === 'show';
  const ex = d.extra || {};
  const cast = ex.cast || [];
  const people = isShow ? ex.creators : ex.directors;
  const facts = aboutFacts(d, ex, people, isShow);
  const seasons = d.seasons || [];
  const wanted = Number(q.get('season') ?? NaN);
  let season = seasons.find(s => s.season === wanted) || seasons.find(s => s.id === d.selected_season)
    || seasons.find(s => play && s.season === play.season) || seasons.find(s => s.season !== 0) || seasons[0];
  const p = d.progress;
  const resumePct = p && !p.completed && p.duration ? Math.min(100, p.position / p.duration * 100) : 0;

  mount(view(), html`${stageHtml(art)}
    <article class="detail">
      <section class="d-hero">
        <div class="d-head">
          ${d.logo ? html`<img class="d-logo" src="${img(d.logo, 780)}" alt="${d.title}">` : html`<h1 class="d-title">${d.title}</h1>`}
          ${d.tagline ? html`<p class="d-tagline">${d.tagline}</p>` : ''}
          ${detailChips(d, file)}
          ${resumePct ? html`<div class="d-progress"><span class="bar"><i style="width:${resumePct.toFixed(1)}%"></i></span>
            ${fmtTime(p.duration - p.position)} left</div>` : ''}
          ${d.overview ? html`<p class="d-overview clamp" title="Show the full description">${d.overview}</p>`
            : (d.matched ? '' : html`<p class="d-overview" style="opacity:.6">No description yet.${state.user.is_admin ? ' Add a TMDB key in Settings › Metadata › TMDB and language, or fix the match.' : ''}</p>`)}
          <div class="actions d-actions">
            ${play ? html`<a class="btn primary" id="play-btn" href="#/play/${play.item_id}">${icon('play')}${playLabel(play)}</a>` : ''}
            ${play?.action === 'resume' ? html`<a class="btn glass-btn" href="#/play/${play.item_id}?restart=1" title="From the start">${icon('restart')}<span class="lbl">From the start</span></a>` : ''}
            <button class="btn glass-btn" id="trailer-btn" title="Trailer" hidden>${icon('film')}<span class="lbl">Trailer</span></button>
            <button class="btn glass-btn ${d.in_watchlist ? 'on' : ''}" id="list-btn" title="My list">${icon(d.in_watchlist ? 'check' : 'plus')}<span class="lbl">My list</span></button>
            ${file ? html`<button class="btn glass-btn icon" id="subs-btn" aria-label="Subtitles" title="Subtitles">${icon('subs')}</button>` : ''}
            ${file || (isShow && play) ? html`<button class="btn glass-btn icon" id="video-btn" aria-label="Video" title="Video">${icon('video')}</button>
            <button class="btn glass-btn icon" id="audio-btn" aria-label="Audio" title="Audio">${icon('audio')}</button>` : ''}
            <button class="btn glass-btn icon" id="more-btn" aria-label="More actions">${raw('<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>')}</button>
          </div>
        </div>
        <div class="d-aside" id="d-aside"></div>
      </section>

      ${isShow && season ? html`<section class="glass d-panel" id="episodes-section">
        <div class="d-panel-head">
          ${seasons.length > 1
            ? html`<div class="seg season-tabs" role="tablist">${seasons.map(s => html`<button type="button" role="tab" data-season="${s.season}" class="${s === season ? 'on' : ''}">${s.title}</button>`)}</div>`
            : html`<h2>${season.title}</h2>`}
          <button class="btn small glass-btn" id="season-watched"></button>
        </div>
        <div class="episodes" id="episodes"></div></section>` : ''}

      ${cast.length ? html`<section class="glass d-panel"><h2>Cast</h2><div class="cast-row">${cast.map(c => html`
        <a class="face" href="#/person?name=${encodeURIComponent(c.name)}">
          ${c.profile ? html`<img loading="lazy" src="${img(c.profile, 185)}" alt="">` : html`<span class="ph">${c.name[0]}</span>`}
          <span class="n">${c.name}</span><span class="c">${c.character || ''}</span></a>`)}</div></section>` : ''}

      <section class="glass d-panel d-info">
        <div class="card poster"><div class="frame">${d.poster ? html`<img loading="lazy" src="${img(d.poster, 342)}" alt="">` : genPoster(d)}</div></div>
        <div>
          <div class="about-head"><h2>About</h2><div class="ratings" id="about-ratings">${d.rating ? ratingBadge('TMDB', d.rating.toFixed(1), 'tmdb') : ''}${ex.imdb_rating
            ? ratingBadge('IMDb', Number(ex.imdb_rating).toFixed(1), 'imdb', ex.imdb_votes ? `IMDb · ${Number(ex.imdb_votes).toLocaleString()} votes` : 'IMDb') : ''}</div></div>
          <div id="about-facts">${aboutBody(facts, ex)}</div>
          <div id="about-awards"></div>
          <div id="about-keywords">${keywordChips(ex)}</div>
          <div id="about-wiki"></div>
          <div class="ext-links" id="about-links">${externalLinks(d, ex, null)}</div>
          ${d.files?.length > 1 ? html`<div class="field" style="max-width:460px;margin:18px 0 0"><label for="version">Version</label>
            <select class="input" id="version">${d.files.map(f => html`<option value="${f.id}" ${f === file ? raw('selected') : ''}>${f.resolution} ${(f.video_codec || '').toUpperCase()} · ${fmtBytes(f.size)} · ${f.filename}</option>`)}</select></div>` : ''}
          ${techLine(file)}
        </div>
      </section>
      <div id="about-collection"></div>
      ${d.similar?.length ? html`<div style="margin-top:34px">${row({ title: 'More like this', items: d.similar })}</div>` : ''}
    </article>`);
  wireStage();
  if (d.kind === 'movie' || isShow) loadAbout(d, ex);

  const ov = view().querySelector('.d-overview.clamp');
  ov?.addEventListener('click', () => ov.classList.toggle('clamp'));
  const playBtn = $('#play-btn');
  let chosenFile = file;
  // Video and Audio, beside Subtitles (1.39.0). A film's own; on a show's page those of the episode Play would start.
  const about = isShow ? null : d;
  const playable = async () => {
    if (about) return about;
    try { return await api.get(`/api/items/${play.item_id}`); } catch (ex) { toast(ex.message, 'error'); return null; }
  };
  const save = async (t, body) => {
    try { t.chosen = (await api.put(`/api/items/${t.id}/tracks`, body)).chosen; return true; } catch (ex) { toast(ex.message, 'error'); return false; }
  };
  const useVersion = async (t, f) => {
    if (!await save(t, { file_id: f.id })) return false;
    if (t === d) {
      chosenFile = f;
      const pick = $('#version');
      if (pick) pick.value = String(f.id);
      const tech = view().querySelector('.d-info .tech');
      if (tech) tech.outerHTML = String(techLine(f));
    }
    tracksChanged(t.id, { fileId: f.id });
    return true;
  };
  const versionOf = (t) => (t === d ? chosenFile : t.files?.find(f => f.id === t.chosen?.file_id) || t.files?.[0]);
  const nameOf = (t) => (isShow ? `${t.season != null ? `S${t.season} E${t.index} · ` : ''}${t.title}` : '');
  $('#version')?.addEventListener('change', async (e) => {
    const f = d.files.find(x => String(x.id) === e.target.value);
    if (f && !await useVersion(d, f)) e.target.value = String(chosenFile.id);
  });
  $('#video-btn')?.addEventListener('click', async () => {
    const t = await playable();
    if (t?.files?.length) openVideoDialog({ title: nameOf(t), files: t.files, file: versionOf(t), pick: (f) => useVersion(t, f) });
  });
  $('#audio-btn')?.addEventListener('click', async () => {
    const t = await playable();
    if (!t?.files?.length) return;
    const f = versionOf(t);
    openAudioDialog({ title: nameOf(t), file: f, picked: t.chosen?.audio, prefs: state.prefs, forShow: isShow, pick: async (a) => {
      if (!await save(t, { audio_index: a ? a.index : null, file_id: f.id })) return false;
      tracksChanged(t.id, { audio: a });
      return t.chosen.audio;
    } });
  });
  $('#list-btn').addEventListener('click', async (e) => {
    const btn = e.currentTarget, on = !btn.classList.contains('on');
    await api.post(`/api/items/${d.id}/watchlist`, { on });
    btn.classList.toggle('on', on);
    mount(btn, html`${icon(on ? 'check' : 'plus')}<span class="lbl">My list</span>`);
    toast(on ? `Added ${d.title} to My list` : `Removed ${d.title} from My list`);
  });
  $('#subs-btn')?.addEventListener('click', () => openSubtitleDialog(d, chosenFile));
  $('#more-btn').addEventListener('click', (e) => {
    const watched = isShow ? d.unwatched === 0 : d.progress?.completed;
    const items = [{
      label: watched ? 'Mark as unwatched' : (isShow ? 'Mark every episode watched' : 'Mark as watched'),
      action: async () => { await api.post(`/api/items/${d.id}/watched`, { watched: !watched }); refreshView(); },
    }];
    if (file) items.push({ label: 'Download original file', action: () => { location.href = `/api/stream/file/${chosenFile.id}?download=1`; } });
    if (state.user.is_admin) items.push(...adminItemMenu(d));
    popMenu(e.currentTarget, items);
  });

  if (isShow && season) {
    const renderEpisodes = () => {
      mount($('#episodes'), season.episodes.map(ep => {
        const pr = ep.progress;
        const pct = pr && !pr.completed && pr.duration ? Math.min(100, pr.position / pr.duration * 100) : 0;
        return html`<div class="episode" tabindex="0" role="link" data-play="${ep.id}" id="ep-${ep.id}">
          <div class="num">${ep.index ?? '·'}</div>
          <div class="frame">${ep.thumb ? html`<img loading="lazy" src="${img(ep.thumb, 500)}" alt="">` : genPoster({ title: ep.title })}
            ${pct ? html`<div class="progress"><i style="width:${pct.toFixed(1)}%"></i></div>` : ''}</div>
          <div><h4>${ep.title}${pr?.completed ? html`<span class="watched" title="Watched">${icon('check')}</span>` : ''}</h4>
            ${ep.overview ? html`<p class="clamp-3">${ep.overview}</p>` : ''}</div>
          <div class="rt">${ep.runtime ? `${ep.runtime}m` : ''}</div></div>`;
      }));
      $('#season-watched').textContent = season.unwatched ? 'Mark season watched' : 'Mark season unwatched';
    };
    const pickSeason = (num) => {
      season = seasons.find(s => String(s.season) === String(num)) || season;
      history.replaceState(history.state, '', `#/item/${d.id}?season=${season.season}`);
      view().querySelectorAll('[data-season]').forEach(b => b.classList.toggle('on', b.dataset.season === String(season.season)));
      renderEpisodes();
    };
    renderEpisodes();
    view().querySelectorAll('[data-season]').forEach(b => b.addEventListener('click', () => pickSeason(b.dataset.season)));
    $('#season')?.addEventListener('change', (e) => pickSeason(e.target.value));
    $('#season-watched').addEventListener('click', async () => {
      await api.post(`/api/items/${season.id}/watched`, { watched: season.unwatched > 0 });
      refreshView();
    });
    $('#episodes').addEventListener('click', (e) => {
      const ep = e.target.closest('[data-play]');
      if (ep) location.hash = `#/play/${ep.dataset.play}`;
    });
    $('#episodes').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && e.target.dataset.play) location.hash = `#/play/${e.target.dataset.play}`;
    });
    const target = q.get('episode') && $(`#ep-${q.get('episode')}`);
    if (target) setTimeout(() => target.scrollIntoView({ block: 'center' }), 50);
  }

  startExtras(d, {
    onTrailer: (t) => {
      const b = $('#trailer-btn');
      if (!b) return;
      b.hidden = false;
      b.onclick = () => openTrailer(t.key);
    },
  });
}

function albumDetail(d) {
  const total = d.tracks.reduce((s, t) => s + (t.duration || 0), 0);
  const multiDisc = new Set(d.tracks.map(t => t.disc)).size > 1;
  const queue = d.tracks.map(t => ({ id: t.id, title: t.title, artist: t.artist || d.artist, album: d.title, cover: d.poster, duration: t.duration, albumId: d.id }));
  mount(view(), html`${stageHtml(d.poster, { soft: true })}
    <article class="detail">
      <section class="d-hero" style="min-height:auto;padding-top:clamp(60px,12vh,140px);grid-template-columns:auto minmax(0,1fr);align-items:end">
        <div class="card square" style="width:clamp(170px,20vw,280px)"><div class="frame" style="box-shadow:0 24px 60px rgb(var(--deep-rgb) / .55)">
          ${d.poster ? html`<img src="${img(d.poster, 500)}" alt="">` : genPoster(d)}</div></div>
        <div class="d-head">
          <h1 class="d-title" style="font-size:clamp(40px,6vw,84px)">${d.title}</h1>
          <div class="chips"><span class="chip-g score">${d.artist}</span>${d.year ? html`<span class="chip-g">${d.year}</span>` : ''}
            <span class="chip-g">${d.tracks.length} track${d.tracks.length === 1 ? '' : 's'} · ${fmtTime(total)}</span>
            ${(d.genres || []).map(g => html`<span class="chip-g">${g}</span>`)}</div>
          <div class="actions" style="margin-top:8px">
            <button class="btn primary" id="play-album">${icon('play')}Play</button>
            <button class="btn glass-btn" id="shuffle-album">${icon('shuffle')}Shuffle</button>
          </div>
        </div>
      </section>
      <section class="glass d-panel"><table class="tracks"><tbody>${d.tracks.map((t, i) => html`
        ${multiDisc && (i === 0 || d.tracks[i - 1].disc !== t.disc) ? html`<tr><td colspan="3" style="color:var(--muted);font-weight:600;cursor:default">Disc ${t.disc}</td></tr>` : ''}
        <tr data-i="${i}" class="${currentTrackId() === t.id ? 'playing' : ''}" tabindex="0">
          <td class="no">${t.index ?? i + 1}</td>
          <td>${t.title}${t.artist && t.artist !== d.artist ? html`<div style="font-size:13px;color:var(--muted)">${t.artist}</div>` : ''}</td>
          <td class="dur">${fmtTime(t.duration)}</td></tr>`)}</tbody></table></section>
      ${d.more_by_artist?.length ? html`<div style="margin-top:34px">${row({ title: `More by ${d.artist}`, items: d.more_by_artist })}</div>` : ''}
    </article>`);
  wireStage();
  $('#play-album').addEventListener('click', () => playTracks(queue, 0));
  $('#shuffle-album').addEventListener('click', () => playTracks([...queue].sort(() => Math.random() - .5), 0));
  view().querySelector('.tracks').addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-i]');
    if (tr) playTracks(queue, Number(tr.dataset.i));
  });
}

// ---------------------------------------------------------------- audiobooks
// Play and ⋮ on book pictures (library, rows, search): work everywhere without opening the book first.
async function bookCardAction(e) {
  const playEl = e.target.closest('[data-book-play]');
  const menuEl = e.target.closest('[data-book-menu]');
  if (!playEl && !menuEl) return;
  if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
  e.preventDefault(); e.stopPropagation();
  const id = Number((playEl || menuEl).dataset.bookPlay || (playEl || menuEl).dataset.bookMenu);
  let d;
  try { d = await api.get(`/api/items/${id}`); } catch (ex) { toast(ex.message, 'error'); return; }
  const p = d.progress;
  const at = p && !p.completed ? p.position || 0 : 0;
  if (playEl) {
    if (currentBookId() === id) toggleMusic(); else playBook(d, at);
    return;
  }
  const playing = currentBookId() === id;
  const items = [
    { heading: d.title },
    { label: playing ? (musicPaused() ? 'Resume' : 'Pause') : at > 5 ? `Continue (${fmtTime(at)})` : 'Play',
      action: () => (playing ? toggleMusic() : playBook(d, at)) },
  ];
  if (at > 5) items.push({ label: 'Start from the beginning', action: () => playBook(d, 0) });
  items.push(
    { label: 'Open the book', action: () => { location.hash = `#/item/${id}`; } },
    { label: d.in_watchlist ? 'Remove from My list' : 'Add to My list', action: async () => {
      await api.post(`/api/items/${id}/watchlist`, { on: !d.in_watchlist });
      toast(d.in_watchlist ? `Removed ${d.title} from My list` : `Added ${d.title} to My list`);
    } },
    { label: p?.completed ? 'Mark as not finished' : 'Mark as finished', action: async () => {
      await api.post(`/api/items/${id}/watched`, { watched: !p?.completed }); refreshView();
    } },
  );
  if (d.files?.length === 1) items.push({ label: 'Download the file', action: () => { location.href = `/api/stream/file/${d.files[0].id}?download=1`; } });
  if (state.user.is_admin) items.push({ sep: true }, ...adminItemMenu(d));
  popMenu(menuEl, items);
}
document.addEventListener('click', bookCardAction, true);
document.addEventListener('keydown', bookCardAction, true);

const hoursMin = (sec) => fmtRuntime(Math.max(1, Math.round((sec || 0) / 60)));
function seriesLine(i) { return i.series ? `${i.series}${i.series_index ? ` · Book ${i.series_index}` : ''}` : ''; }

function bookRow(i) {
  const href = `#/item/${i.id}`;
  const p = i.progress;
  return html`<article class="drow square">
    <a class="dthumb" href="${href}">${i.poster ? html`<img loading="lazy" src="${img(i.poster, 342)}" alt="">` : genPoster(i)}
      ${p && !p.completed && p.duration ? html`<span class="progress"><i style="width:${Math.min(100, p.position / p.duration * 100).toFixed(1)}%"></i></span>` : ''}</a>
    <div class="dinfo">
      <a class="dt" href="${href}">${i.title}</a>
      <div class="dmeta">${[seriesLine(i), i.artist, i.runtime ? fmtRuntime(i.runtime) : '', i.year].filter(Boolean).join(' · ')}${p?.completed ? html` · <span class="good">Finished</span>` : ''}</div>
      ${i.narrator ? html`<div class="dgen">Read by ${i.narrator}</div>` : ''}
      ${i.overview ? html`<p class="dover">${i.overview}</p>` : ''}
    </div>
  </article>`;
}

function bookDetail(d, q) {
  const total = d.duration || 0;
  const p = d.progress;
  const at = p && !p.completed ? p.position || 0 : 0;
  const ex = d.extra || {};
  const series = ex.series ? `${ex.series}${ex.series_index ? ` · Book ${ex.series_index}` : ''}` : '';
  const chapters = d.chapters || [];
  const mine = () => currentBookId() === d.id;
  const playLabel = () => {
    if (mine()) return musicPaused() ? ['play', 'Resume'] : ['pause', 'Pause'];
    if (at > 5) return ['play', `Continue · ${hoursMin(total - at)} left`];
    return ['play', p?.completed ? 'Listen again' : 'Play'];
  };
  const [pi, pl] = playLabel();
  mount(view(), html`${stageHtml(d.poster, { soft: true })}
    <article class="detail book-detail">
      <section class="d-hero bk-hero">
        <div class="card square bk-cover"><div class="frame">
          ${d.poster ? html`<img src="${img(d.poster, 500)}" alt="">` : genPoster(d)}</div></div>
        <div class="d-head">
          ${series ? html`<div class="bk-series">${series}</div>` : ''}
          <h1 class="d-title bk-title">${d.title}</h1>
          <div class="bk-by">${d.artist ? html`by <a href="#/search?q=${encodeURIComponent(d.artist)}">${d.artist}</a>` : ''}${ex.narrator ? html`<span class="bk-narr"> · read by ${ex.narrator}</span>` : ''}</div>
          <div class="chips">${d.year ? html`<span class="chip-g">${d.year}</span>` : ''}
            ${total ? html`<span class="chip-g">${hoursMin(total)}</span>` : ''}
            ${chapters.length ? html`<span class="chip-g">${chapters.length} chapters</span>` : ''}
            ${(d.genres || []).map(g => html`<span class="chip-g">${g}</span>`)}</div>
          ${at > 5 ? html`<div class="bk-progress"><span class="progress"><i style="width:${Math.min(100, at / total * 100).toFixed(1)}%"></i></span>
            <span>${fmtTime(at)} of ${fmtTime(total)}</span></div>` : ''}
          <div class="actions" style="margin-top:10px">
            <button class="btn primary" id="bk-play">${icon(pi)}<span>${pl}</span></button>
            ${at > 5 ? html`<button class="btn glass-btn" id="bk-restart">${icon('restart')}Start over</button>` : ''}
            <button class="btn glass-btn icon-btn ${d.in_watchlist ? 'on' : ''}" id="list-btn">${icon(d.in_watchlist ? 'check' : 'plus')}<span class="lbl">My list</span></button>
            <button class="btn glass-btn icon-btn" id="more-btn" aria-label="More">${icon('dots')}</button>
          </div>
          ${d.overview ? html`<p class="d-overview bk-overview">${d.overview}</p>` : ''}
        </div>
      </section>
      ${chapters.length ? html`<section class="glass d-panel"><h2>Chapters</h2><table class="tracks bk-chapters"><tbody>${chapters.map((c, n) => html`
        <tr data-c="${n}" tabindex="0"><td class="no">${n + 1}</td><td>${c.title}</td>
          <td class="dur">${fmtTime((chapters[n + 1]?.start ?? total) - c.start)}</td></tr>`)}</tbody></table></section>` : ''}
      ${d.series_books?.length ? html`<div style="margin-top:34px">${row({ title: `${ex.series} series`, items: d.series_books })}</div>` : ''}
      ${d.more_by_author?.length ? html`<div style="margin-top:34px">${row({ title: `More by ${d.artist}`, items: d.more_by_author })}</div>` : ''}
    </article>`);
  wireStage();
  const btn = $('#bk-play');
  const paint = () => {
    if (!btn.isConnected) return;
    const [ic, label] = playLabel();
    mount(btn, html`${icon(ic)}<span>${label}</span>`);
    const cur = mine() ? bookPosition() : at;
    $$('.bk-chapters tr[data-c]').forEach((tr) => {
      const n = Number(tr.dataset.c);
      tr.classList.toggle('playing', mine() && cur >= chapters[n].start - 0.5 && cur < (chapters[n + 1]?.start ?? Infinity));
    });
  };
  btn.addEventListener('click', () => {
    if (mine()) toggleMusic(); else playBook(d, at);
    setTimeout(paint, 150);
  });
  $('#bk-restart')?.addEventListener('click', () => { playBook(d, 0); setTimeout(paint, 150); });
  view().querySelector('.bk-chapters')?.addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-c]');
    if (!tr) return;
    const n = Number(tr.dataset.c);
    if (mine()) jumpToChapter(n); else playBook(d, chapters[n].start);
    setTimeout(paint, 150);
  });
  const timer = setInterval(paint, 1000);
  onCleanup(() => clearInterval(timer));
  $('#list-btn').addEventListener('click', async (e) => {
    const b = e.currentTarget, on = !b.classList.contains('on');
    await api.post(`/api/items/${d.id}/watchlist`, { on });
    b.classList.toggle('on', on);
    mount(b, html`${icon(on ? 'check' : 'plus')}<span class="lbl">My list</span>`);
    toast(on ? `Added ${d.title} to My list` : `Removed ${d.title} from My list`);
  });
  $('#more-btn').addEventListener('click', (e) => {
    const items = [{
      label: p?.completed ? 'Mark as not finished' : 'Mark as finished',
      action: async () => { await api.post(`/api/items/${d.id}/watched`, { watched: !p?.completed }); refreshView(); },
    }];
    if (d.files?.length === 1) items.push({ label: 'Download the file', action: () => { location.href = `/api/stream/file/${d.files[0].id}?download=1`; } });
    if (state.user.is_admin) items.push(...adminItemMenu(d));
    popMenu(e.currentTarget, items);
  });
  if (q.get('play') && !mine()) { playBook(d, at); setTimeout(paint, 150); }
}

function photoAlbumDetail(d, q) {
  const cover = d.photos[0]?.full;
  mount(view(), html`${cover ? html`<div class="stage soft" id="stage" aria-hidden="true">
      <div class="stage-art" style="background-image:url('${cover}')"></div><div class="stage-shade"></div><div class="stage-dim"></div></div>` : ''}
    <article class="detail"><div class="page">
      <div class="page-head"><div><h1 class="page-title">${d.title}</h1>
        <div class="page-sub">${d.photos.length} photo${d.photos.length === 1 ? '' : 's'}${d.year ? ` · ${d.year}` : ''}</div></div></div>
      <div class="photo-grid">${d.photos.map((p, i) => html`<a href="#" data-i="${i}" aria-label="${p.title}">
        <img loading="lazy" src="${p.thumb}?w=500" alt="" ${p.width && p.height ? raw(`width="${esc(p.width)}" height="${esc(p.height)}"`) : ''}></a>`)}</div></div></article>`);
  wireStage();
  view().querySelector('.photo-grid').addEventListener('click', (e) => {
    const a = e.target.closest('a[data-i]');
    if (!a) return;
    e.preventDefault();
    lightbox(d.photos, Number(a.dataset.i), d.id);
  });
  if (q.get('photo')) {
    // ?photo=first is what another device asks for ("show the Greece photos on the TV", remote.js)
    const open = q.get('photo') === 'first' ? 0 : d.photos.findIndex(p => String(p.id) === q.get('photo'));
    if (open >= 0) lightbox(d.photos, open, d.id);
  }
}

// The photo being shown, for remote control (remote.js, 1.26.0): which album, which photo, and a way
// to step through them that is the same as pressing the arrows.
let shownPhotos = null;
export function photoStatus() {
  return shownPhotos && document.body.contains(shownPhotos.el)
    ? { album_id: shownPhotos.albumId, photo_index: shownPhotos.index(), photo_count: shownPhotos.count } : null;
}
export function photoStep(n) {
  if (!shownPhotos || !document.body.contains(shownPhotos.el)) return false;
  return shownPhotos.step(n);
}

function lightbox(photos, index, albumId = null) {
  const el = document.createElement('div');
  el.className = 'lightbox';
  el.setAttribute('role', 'dialog');
  document.body.append(el);
  const show = () => {
    const p = photos[index];
    mount(el, html`<div class="lb-top"><span>${index + 1} / ${photos.length}</span>
        <button class="pbtn" data-close aria-label="Close">${icon('close')}</button></div>
      <div class="lb-stage"><img src="${p.full}" alt="${p.title}">
        ${index > 0 ? html`<button class="pbtn big nav prev" data-step="-1" aria-label="Previous">${icon('back')}</button>` : ''}
        ${index < photos.length - 1 ? html`<button class="pbtn big nav next" data-step="1" aria-label="Next">${icon('next')}</button>` : ''}</div>
      <div class="lb-bottom">${p.title}${p.taken ? ` · ${p.taken.slice(0, 16)}` : ''}${p.camera ? ` · ${p.camera}` : ''}</div>`);
    if (photos[index + 1]) new Image().src = photos[index + 1].full;
  };
  const close = () => { el.remove(); document.removeEventListener('keydown', onKey); window.removeEventListener('hashchange', close); };
  window.addEventListener('hashchange', close);
  const step = (n) => { const next = index + n; if (next >= 0 && next < photos.length) { index = next; show(); return true; } return false; };
  shownPhotos = { el, albumId, count: photos.length, index: () => index, step };
  const onKey = (e) => {
    if (e.key === 'Escape') close();
    if (e.key === 'ArrowRight') step(1);
    if (e.key === 'ArrowLeft') step(-1);
  };
  el.addEventListener('click', (e) => {
    if (e.target.closest('[data-close]')) close();
    const s = e.target.closest('[data-step]');
    if (s) step(Number(s.dataset.step));
  });
  document.addEventListener('keydown', onKey);
  // touch: swipe sideways for the next or previous photo, swipe down to close
  let x0 = null, y0 = 0;
  el.addEventListener('touchstart', (e) => { if (e.touches.length === 1) { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; } }, { passive: true });
  el.addEventListener('touchend', (e) => {
    if (x0 == null) return;
    const dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.4) step(dx < 0 ? 1 : -1);
    else if (dy > 90 && dy > Math.abs(dx) * 1.4) close();
  });
  show();
}

// ---------------------------------------------------------------- pick
// `#/pick?ids=12,34,56` — a short list put on screen by something else (Vlad's voice assistant, when a
// spoken name fits more than one title), numbered so he can say "the second one". Choosing a picture
// plays it rather than opening its page: that is what was asked for out loud. The server leaves out
// anything this account may not see and keeps the order it was given.
async function pick(q) {
  const ids = (q.get('ids') || '').split(',').map(s => s.trim()).filter(s => /^\d{1,12}$/.test(s)).join(',');
  const r = ids ? await api.get(`/api/pick?ids=${ids}`) : { titles: [] };
  const n = r.titles.length;
  mount(view(), html`<div class="page pick-page">
    <div class="page-head"><div><h1 class="page-title">Which one?</h1>
      <div class="page-sub">${n ? `${n} title${n === 1 ? '' : 's'} — choose one to play` : ''}</div></div></div>
    ${n ? html`<div class="grid ${wideArt() && !nfx() ? 'landscape' : 'poster'} no-preview" id="pick-grid">${r.titles.map((t, i) =>
        posterCard(t, { captioned: true, sub: [String(i + 1), t.year].filter(Boolean).join(' · ') }))}</div>`
      : html`<div class="empty"><h3>Nothing to choose from</h3><p>None of these titles are in a library you can see.</p></div>`}</div>`);
  $('#pick-grid')?.addEventListener('click', async (e) => {
    // The picture and the name play; the card's own buttons (its menu, its play button) keep their jobs.
    if (e.target.closest('button') || !e.target.closest('a[href]')) return;
    const c = e.target.closest('.card[data-id]');
    if (!c) return;
    e.preventDefault();
    e.stopPropagation();
    const p = await api.get(`/api/items/${c.dataset.id}/playable`).catch(() => null);
    if (p?.playable) location.hash = `#/play/${p.item_id}`;
    else location.hash = `#/item/${c.dataset.id}`;          // not playable: its page says why
  }, true);
}

async function person(name) {
  const d = await api.get(`/api/people?name=${encodeURIComponent(name || '')}`);
  mount(view(), html`<div class="page">
    <div class="page-head"><div style="display:flex;gap:22px;align-items:center">
      ${d.profile ? html`<img src="${img(d.profile, 185)}" alt="" style="width:96px;height:96px;border-radius:50%;object-fit:cover">` : ''}
      <div><h1 class="page-title">${d.name}</h1><div class="page-sub">${d.items.length} title${d.items.length === 1 ? '' : 's'} on this server</div></div></div></div>
    <div class="grid ${wideArt() && !nfx() ? 'landscape' : 'poster'}">${d.items.map(i => posterCard(i, { captioned: true, sub: [i.character ? `as ${i.character}` : '', ...(i.roles || [])].filter(Boolean).join(' · ') || i.year }))}</div></div>`);
}

// My list: the same pictures as on Home, but static (no previews or trailers on hover) and editable:
// a round select button shows on a picture as you point at it; pick one or several, then remove them.
async function mylist() {
  // 1.28.0: what you put on My list from Out Now is here too, marked as not on the server yet, until
  // the day it arrives — then the library title takes its place, already on My list.
  const [lib, wish] = await Promise.all([api.get('/api/watchlist'),
    api.get('/api/outnow/wishes').catch(() => ({ titles: [] }))]);
  const wishes = (wish.titles || []).map(w => ({ ...w, label: `Not on the server yet · ${w.label}` }));
  const items = [...lib, ...wishes];
  const count = (n) => `${n} saved`;
  mount(view(), html`<div class="page mylist-page">
    <div class="page-head"><div><h1 class="page-title">My list</h1><div class="page-sub" id="ml-count">${count(items.length)}</div></div></div>
    ${items.length ? html`<div class="grid ${wideArt() && !nfx() ? 'landscape' : 'poster'} no-preview" id="ml-grid">${items.map(i => i.kind === 'outnow' ? outnowCard(i) : i.kind === 'album' || i.kind === 'book' ? squareCard(i) : posterCard(i, { captioned: true }))}</div>`
      : html`<div class="empty"><h3>Your list is empty</h3><p>Use the My list button on any movie or show to keep it here for later.</p></div>`}
    <div class="ml-bar" id="ml-bar" hidden>
      <span class="ml-n" id="ml-n"></span>
      <button type="button" class="btn ghost small" id="ml-all">Select all</button>
      <button type="button" class="btn ghost small" id="ml-clear">Clear</button>
      <button type="button" class="btn primary small" id="ml-remove">${icon('trash')}Remove from My list</button>
    </div></div>`);
  const grid = $('#ml-grid');
  if (!grid) return;
  const page = grid.closest('.mylist-page');
  const titleOf = (c) => items.find(i => String(i.id) === c.dataset.id)?.title || '';
  grid.querySelectorAll('.card[data-id]').forEach((c) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'ml-check';
    b.setAttribute('aria-pressed', 'false');
    b.setAttribute('aria-label', `Select ${titleOf(c)}`);
    b.title = 'Select';
    mount(b, icon('check'));
    c.append(b);
  });
  const selected = () => [...grid.querySelectorAll('.card.selected')];
  const update = () => {
    const n = selected().length;
    page.classList.toggle('selecting', n > 0);
    $('#ml-bar').hidden = n === 0;
    $('#ml-n').textContent = `${n} selected`;
  };
  const toggle = (c, on = !c.classList.contains('selected')) => {
    c.classList.toggle('selected', on);
    const b = c.querySelector('.ml-check');
    b.setAttribute('aria-pressed', String(on));
    b.title = on ? 'Selected' : 'Select';
    update();
  };
  // the select button always selects; while something is selected, a click on a picture selects it too
  grid.addEventListener('click', (e) => {
    const c = e.target.closest('.card[data-id]');
    if (!c) return;
    if (e.target.closest('.ml-check') || (page.classList.contains('selecting') && !e.target.closest('.card-tools'))) {
      e.preventDefault(); e.stopPropagation();
      toggle(c);
    }
  }, true);
  $('#ml-all').addEventListener('click', () => grid.querySelectorAll('.card[data-id]').forEach(c => toggle(c, true)));
  $('#ml-clear').addEventListener('click', () => selected().forEach(c => toggle(c, false)));
  const onKey = (e) => { if (e.key === 'Escape' && selected().length) selected().forEach(c => toggle(c, false)); };
  document.addEventListener('keydown', onKey);
  onCleanup(() => document.removeEventListener('keydown', onKey));
  $('#ml-remove').addEventListener('click', async () => {
    const cards = selected();
    if (!cards.length) return;
    const btn = $('#ml-remove');
    btn.disabled = true;
    const done = [];
    await Promise.all(cards.map(c => api.post(c.dataset.kind === 'outnow'
      ? `/api/outnow/${c.dataset.id.replace('-', '/')}/watchlist` : `/api/items/${c.dataset.id}/watchlist`, { on: false })
      .then(() => done.push(c)).catch(() => {})));
    btn.disabled = false;
    done.forEach(c => { c.classList.add('ml-gone'); setTimeout(() => c.remove(), 250); });
    setTimeout(() => {
      const left = grid.querySelectorAll('.card[data-id]').length;
      $('#ml-count').textContent = count(left);
      update();
      if (!left) refreshView();
    }, 260);
    if (done.length) toast(done.length === 1 ? `Removed ${titleOf(done[0])} from My list` : `Removed ${done.length} titles from My list`);
    if (done.length < cards.length) toast(`${cards.length - done.length} couldn't be removed. Try again.`, 'error');
  });
}

// ---------------------------------------------------------------- the guide
/** What is on, channels down and time across — the page a TV guide has always been.
 *
 *  Programmes are laid out by their real times rather than one box per slot, because a broadcast
 *  schedule is not a grid: a film runs two hours while the news either side of it runs fifteen minutes,
 *  and a guide that pretends otherwise lies about when things start.
 */
/** How large the guide is on a television: the letters, and how many hours are on the screen at once — with larger ones
 *  fewer fit, or every title would be three letters and dots. Kept on the television itself, like the size of the
 *  pictures (1.36.3): "barely visible" from a sofa, where a computer half a metre away shows the same page well. */
const GUIDE_SIZES = [[1, 4], [1.25, 4], [1.5, 3], [1.8, 3], [2.1, 2], [2.5, 2], [3, 1.5]];
const TV_GUIDE = 'lenta.tvGuideSize';
function guideSize() {
  let own = null;
  try { own = localStorage.getItem(TV_GUIDE); } catch { /* no storage: the middle one */ }
  return Math.min(GUIDE_SIZES.length, Math.max(1, Math.round(Number(own)) || 4));
}
/** Written out in pixels, because the engine of 2017 has no variables to do it with. */
function guideStyle(z) {
  const px = (n) => `${Math.round(n * GUIDE_SIZES[z - 1][0])}px`;
  return `html.tv .guide-corner, html.tv .guide-ch { width: ${px(190)}; }
    html.tv .guide-scale { height: ${px(32)}; } html.tv .guide-tick { font-size: ${px(12)}; top: ${px(9)}; }
    html.tv .guide-lane { height: ${px(54)}; } html.tv .guide-ch { padding: ${px(4)} ${px(8)}; }
    html.tv .guide-ch img { width: ${px(44)}; height: ${px(30)}; margin-right: ${px(7)}; } html.tv .guide-ch span { font-size: ${px(12.5)}; max-height: ${px(30)}; }
    html.tv .guide-prog { padding: ${px(3)} ${px(7)}; } html.tv .guide-prog b { font-size: ${px(13)}; } html.tv .guide-prog small { font-size: ${px(11)}; }`;
}

async function guide(query) {
  const tv = tvMode();
  let size = guideSize(), hours = tv ? GUIDE_SIZES[size - 1][1] : 4, redraw = 0;
  const startOf = (t) => { const d = new Date(t); d.setMinutes(d.getMinutes() < 30 ? 0 : 30, 0, 0); return d; };
  let from = Number(query.get('t')) || startOf(Date.now()).getTime() / 1000;
  const draw = async () => {
    let data;
    try { data = await api.get(`/api/livetv/epg?start=${Math.round(from)}&hours=${hours}`); }
    catch (ex) { mount(view(), html`<div class="page"><div class="empty"><h3>The guide didn't load</h3>
      <p>${ex.message}</p></div></div>`); return; }
    const span = data.stop - data.start;
    const withAny = data.channels.filter(c => c.programmes.length);
    const ticks = [];
    for (let t = data.start; t < data.stop; t += 1800) ticks.push(t);
    const clock = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const at = Date.now() / 1000;
    if (tv && !location.hash.startsWith('#/guide')) return;      // left while it was loading
    mount(view(), html`<div class="page guide-page">
      ${tv ? html`<style id="guide-size">${raw(guideStyle(size))}</style>` : ''}
      <div class="page-head"><div><div class="page-sub">Live TV</div><h1 class="page-title">Guide</h1></div>
        <div class="guide-nav">
          ${tv ? html`<label class="guide-zoom">Size<input type="range" class="zoom" id="guide-zoom" min="1" max="${GUIDE_SIZES.length}" step="1" value="${size}"
            aria-label="Size of the guide"></label>` : ''}
          <button class="btn small" data-go="-1">${icon('back')}Earlier</button>
          <button class="btn small" data-go="0">Now</button>
          <button class="btn small" data-go="1">Later${icon('next')}</button>
        </div></div>
      ${withAny.length ? html`
        <p class="lead">${new Date(data.start * 1000).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' })}
          · ${withAny.length} of ${data.channels.length} channels have a guide so far.</p>
        <div class="guide-grid" style="--hours:${hours}">
          <div class="guide-times"><div class="guide-corner"></div>
            <div class="guide-scale">${ticks.map(t => html`<span class="guide-tick"
              style="left:${((t - data.start) / span * 100).toFixed(3)}%">${clock(t)}</span>`)}
              ${at > data.start && at < data.stop
                ? html`<span class="guide-now" style="left:${((at - data.start) / span * 100).toFixed(3)}%"></span>` : ''}</div></div>
          ${withAny.map(c => html`<div class="guide-row">
            <a class="guide-ch" href="#/play/live/${c.id}" title="Watch ${c.name}">
              <img src="/api/livetv/channels/${c.id}/logo" alt="" loading="lazy"><span>${c.name}</span>${c.back ? backMark(c.back) : ''}</a>
            <div class="guide-lane">
              ${at > data.start && at < data.stop
                ? html`<span class="guide-now" style="left:${((at - data.start) / span * 100).toFixed(3)}%"></span>` : ''}
              ${c.programmes.map(p => {
                const l = Math.max(0, (p.start - data.start) / span);
                const r = Math.min(1, (p.stop - data.start) / span);
                const can = c.back && p.start < at - 60 && p.start > at - c.back * 3600;         // it can still be watched (1.40.0)
                return html`<button type="button" class="guide-prog ${p.start <= at && p.stop > at ? 'on' : ''}"
                  data-from="${can ? Math.round(p.start) : ''}" data-over="${p.stop <= at ? 1 : ''}"
                  style="left:${(l * 100).toFixed(3)}%;width:${((r - l) * 100).toFixed(3)}%"
                  data-prog="${c.id}" data-title="${p.title}" data-when="${slot(p)}"
                  data-sum="${p.summary || ''}" data-desc="${p.description || ''}">
                  <b>${p.title}</b><small>${clock(p.start)}${can ? icon('rewound') : ''}</small></button>`;
              })}
            </div></div>`)}
        </div>`
        : data.missing ? html`<div class="empty"><h3>No guide</h3><p>${guideMissing(data.missing)}</p></div>`
        : html`<div class="empty"><h3>No guide yet</h3>
          <p>With a tuner the guide arrives with the picture: watch a channel for a minute or two and the guide for every
            channel on its multiplex fills itself in. With an internet provider LENTA fetches it a few minutes after the list.</p></div>`}
    </div>`);
    $$('[data-go]').forEach(b => b.addEventListener('click', () => {
      const d = Number(b.dataset.go);
      from = d === 0 ? startOf(Date.now()).getTime() / 1000 : from + d * hours * 3600;
      draw();
    }));
    const zoom = $('#guide-zoom');
    zoom?.addEventListener('input', () => {
      size = Number(zoom.value);
      try { localStorage.setItem(TV_GUIDE, String(size)); } catch { /* for this visit only */ }
      $('#guide-size').textContent = guideStyle(size);
      clearTimeout(redraw);
      if (GUIDE_SIZES[size - 1][1] === hours) return;
      redraw = setTimeout(async () => {              // other hours on the screen: fetched once the slider rests, and the ring stays on it
        if (!zoom.isConnected) return;
        hours = GUIDE_SIZES[size - 1][1];
        const held = document.activeElement === zoom;
        await draw();
        if (held) $('#guide-zoom')?.focus({ preventScroll: true });
      }, 350);
    });
    // A programme is worth a closer look: the grid can only ever show a title and a time.
    $$('[data-prog]').forEach(b => b.addEventListener('click', () => {
      const d = b.dataset;
      const m = modal(html`<h2>${d.title}</h2>
        <p class="lead">${d.when}${d.sum ? ` · ${d.sum}` : ''}</p>
        ${d.desc ? html`<p>${d.desc}</p>` : ''}
        <div class="foot"><button type="button" class="btn" data-close>Close</button>
          ${d.from ? html`<a class="btn${d.over ? '' : ' primary'}" href="#/play/live/${d.prog}">Watch the channel</a>
          <a class="btn${d.over ? ' primary' : ''}" href="#/play/live/${d.prog}?at=${d.from}">${icon('rewound')}From the beginning</a>`
            : html`<a class="btn primary" href="#/play/live/${d.prog}">Watch the channel</a>`}</div>`);
      m.box.querySelectorAll('.foot a').forEach(a => a.addEventListener('click', () => m.close()));
    }));
  };
  await draw();
}

// ---------------------------------------------------------------- Out Now
// What has just come out — films from their earliest release, cinema included; series when they premiere
// or start a new season — in the last month, newest first, and none of it already on this server.
// Every word and picture on these two pages is TMDB's, so TMDB's notice sits at the foot of both.
const TMDB_NOTICE = 'This product uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.';
const outnowCredit = () => html`<p class="outnow-credit"><img src="img/tmdb.svg" alt="TMDB" onerror="this.style.display='none'">${TMDB_NOTICE}</p>`;
const OUTNOW_KINDS = [['any', 'All'], ['movie', 'Movies'], ['show', 'Series']];

const OUTNOW_STATUS = [['', 'Everything'], ['unwatched', 'Unwatched'], ['watched', 'Watched'], ['mylist', 'On My list']];
const OUTNOW_SORTS = [['release', 'Newest released'], ['popularity', 'Most popular'], ['title', 'Title'], ['year', 'Year'], ['rating', 'Rating']];
// 1.29.0 — Coming soon: the year ahead, most anticipated first (Vlad: "the best and highly anticipated
// movies, not just any movie"). A switch inside Out Now, his choice; `when=soon` in the address.
const onDate = (iso) => { const t = new Date(`${iso}T12:00:00`); return isNaN(t) ? iso : t.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }); };
const OUTNOW_WHEN = [['out', 'Out now'], ['soon', 'Coming soon']];
const SOON_SORTS = [['anticipated', 'Most anticipated'], ['release', 'Soonest'], ['title', 'Title'], ['year', 'Year']];

// 1.28.0: the same toolbar a library has — genre, year, watch status, sort, and the size slider — and
// the same tiles, with the hover preview, pencil and ⋮ (Vlad: "add genre, years and all the filter
// possibilities as well"). Each choice is in the address, so Back and a shared link keep it.
async function outnow(q) {
  const kind = OUTNOW_KINDS.some(([k]) => k === q.get('kind')) ? q.get('kind') : 'any';
  const genre = q.get('genre') || '';
  const year = /^\d{4}$/.test(q.get('year') || '') ? q.get('year') : '';
  const status = OUTNOW_STATUS.some(([v]) => v === q.get('status')) ? q.get('status') : '';
  const when = q.get('when') === 'soon' ? 'soon' : 'out';
  // 1.32.0: by country of origin — one country, or the USA and Canada together, or all of Europe
  const country = /^(?:[A-Z]{2}|europe|america)$/.test(q.get('country') || '') ? q.get('country') : '';
  const sorts = when === 'soon' ? SOON_SORTS : OUTNOW_SORTS;
  const sort = sorts.some(([v]) => v === q.get('sort')) ? q.get('sort') : sorts[0][0];
  const params = new URLSearchParams({ kind, sort, when });
  if (genre) params.set('genre', genre);
  if (year) params.set('year', year);
  if (status) params.set('status', status);
  if (country) params.set('country', country);
  const d = await api.get(`/api/outnow?${params}`);
  const n = d.titles.length;
  const narrowed = genre || year || status || country;
  const countryLabel = country === 'europe' ? 'Europe' : country === 'america' ? 'USA and Canada' : countryName(country);
  const span = when === 'soon'
    ? `you do not have, due in the coming year${sort === 'anticipated' ? ' — most anticipated first' : ''}`
    : `from the last ${d.days} days you do not have`;
  const sub = n ? `${n} ${n === 1 ? 'title' : 'titles'} ${span}${genre ? ` · ${genre}` : ''}${year ? ` · ${year}` : ''}${country ? ` · ${countryLabel}` : ''}` : '';
  let empty = '';
  if (!n) {
    empty = !d.enabled
      ? html`<div class="empty"><h3>Out Now needs TMDB</h3><p>${state.user.is_admin ? 'Add a TMDB key in Settings › Metadata, and the month’s new releases appear here.' : 'Ask the person who runs this server to add a TMDB key.'}</p></div>`
      : d.running || !d.updated
        ? html`<div class="empty"><h3>${when === 'soon' ? 'Fetching the year’s coming releases…' : 'Fetching this month’s releases…'}</h3><p>This takes a minute the first time. Come back shortly.</p></div>`
        : narrowed
          ? html`<div class="empty"><h3>Nothing here with these filters</h3><p>Try a different filter.</p></div>`
          : when === 'soon'
            ? html`<div class="empty"><h3>Nothing coming yet</h3><p>${kind === 'any' ? 'The coming year’s list is empty for now. It is fetched again every day.' : 'Try All.'}</p></div>`
            : html`<div class="empty"><h3>Nothing new you do not already have</h3><p>${kind === 'any' ? 'Everything that came out in the last month is on this server.' : 'Try All.'}</p></div>`;
  }
  const style = 'poster';                         // always posters here, whatever the artwork setting (1.31.1)
  const zoom = pictureSize();
  const opt = (v, l, on) => html`<option value="${v}" ${on ? raw('selected') : ''}>${l}</option>`;
  mount(view(), html`<div class="page outnow-page">
    <div class="page-head"><div><h1 class="page-title">Out Now</h1><div class="page-sub">${sub}</div></div>
      <div class="toolbar outnow-toolbar">
        ${d.genres?.length ? html`<select class="input" id="on-genre" aria-label="Genre">${opt('', 'All genres', !genre)}
          ${d.genres.map(g => opt(g.name, g.name, g.name === genre))}</select>` : ''}
        ${outnowCountries(d.countries || [], country, opt)}
        ${d.years?.length ? html`<select class="input" id="on-year" aria-label="Year">${opt('', 'All years', !year)}
          ${d.years.map(y => opt(String(y), String(y), String(y) === year))}</select>` : ''}
        <select class="input" id="on-status" aria-label="Watch status">${OUTNOW_STATUS.map(([v, l]) => opt(v, l, v === status))}</select>
        <select class="input" id="on-sort" aria-label="Sort">${sorts.map(([v, l]) => opt(v, l, v === sort))}</select>
        <div class="lib-view"><input type="range" class="zoom" id="zoom" min="1" max="7" step="1" value="${zoom}"
          aria-label="Size of the pictures" title="Bigger or smaller pictures (fewer or more per row)"></div>
        <div class="seg outnow-when" role="tablist" aria-label="Out now or coming soon">${OUTNOW_WHEN.map(([w, label]) => {
          const p = new URLSearchParams(q); w === 'out' ? p.delete('when') : p.set('when', w); p.delete('sort'); p.delete('year');
          return html`<a role="tab" class="${w === when ? 'on' : ''}" aria-selected="${w === when ? 'true' : 'false'}" href="#/outnow${p.toString() ? `?${p}` : ''}">${label}</a>`; })}</div>
        <div class="seg outnow-kinds" role="tablist" aria-label="Show">${OUTNOW_KINDS.map(([k, label]) => {
          const p = new URLSearchParams(q); k === 'any' ? p.delete('kind') : p.set('kind', k); p.delete('genre');
          return html`<a role="tab" class="${k === kind ? 'on' : ''}" aria-selected="${k === kind ? 'true' : 'false'}" href="#/outnow${p.toString() ? `?${p}` : ''}">${label}</a>`; })}</div>
      </div></div>
    ${n ? html`<div class="grid ${style} zoomable" id="outnow-grid" style="${gridVars(style, zoom)}">${d.titles.map(t => outnowCard(t, { poster: true, rank: (when === 'soon' && sort === 'anticipated') || sort === 'popularity' }))}</div>` : empty}
    ${outnowCredit()}</div>`);
  const update = (key, value) => {
    const p = new URLSearchParams(q);
    value ? p.set(key, value) : p.delete(key);
    if (key === 'sort' && value === sorts[0][0]) p.delete('sort');
    location.hash = `#/outnow${p.toString() ? `?${p}` : ''}`;
  };
  $('#on-genre')?.addEventListener('change', e => update('genre', e.target.value));
  $('#on-year')?.addEventListener('change', e => update('year', e.target.value));
  $('#on-country')?.addEventListener('change', e => update('country', e.target.value));
  $('#on-status').addEventListener('change', e => update('status', e.target.value));
  $('#on-sort').addEventListener('change', e => update('sort', e.target.value));
  if ($('#outnow-grid')) setPictureSize($('#outnow-grid'), style, zoom);
  let saveZoom = 0;
  $('#zoom').addEventListener('input', (e) => {
    const z = Number(e.target.value);
    if ($('#outnow-grid')) setPictureSize($('#outnow-grid'), style, z);
    clearTimeout(saveZoom);
    saveZoom = setTimeout(() => savePictureSize(z), 400);
  });
}

// The country menu (1.32.1, Vlad: "a drop down menu with country selection (USA, Canada, Europe)"): all of
// them, or one of the three. A single country still works in the address (#/outnow?country=FR), and is then
// listed as well so the menu says what is shown.
function outnowCountries(lands, country, opt) {
  const one = /^[A-Z]{2}$/.test(country) && country !== 'US' && country !== 'CA';
  return html`<select class="input" id="on-country" aria-label="Country">${opt('', 'All countries', !country)}
    ${opt('US', 'USA', country === 'US')}${opt('CA', 'Canada', country === 'CA')}${opt('europe', 'Europe', country === 'europe')}
    ${country === 'america' ? opt('america', 'USA and Canada', true) : ''}${one ? opt(country, countryName(country), true) : ''}</select>`;
}

async function outnowTitle(kind, tmdbId) {
  let d;
  try {
    d = await api.get(`/api/outnow/${kind}/${tmdbId}`);
  } catch {
    mount(view(), html`<div class="page"><div class="empty"><h3>No longer on Out Now</h3>
      <p>It has left the list — it is older than a month, or it is on this server now.</p>
      <p><a class="btn" href="#/outnow">Back to Out Now</a></p></div></div>`);
    return;
  }
  const isShow = kind === 'show';
  const chips = [];
  if (d.year) chips.push(html`<span class="chip-g">${d.year}</span>`);
  chips.push(html`<span class="chip-g score">${d.label}</span>`);
  if (d.rank) chips.push(d.when === 'soon'
    ? html`<span class="chip-g score" title="How anticipated, among the coming year’s ${isShow ? 'series' : 'films'}">#${d.rank} most anticipated</span>`
    : html`<span class="chip-g score" title="How popular on TMDB, among this month’s ${isShow ? 'series' : 'films'}">#${d.rank} most popular</span>`);
  if (isShow && d.seasons) chips.push(html`<span class="chip-g">${d.seasons} season${d.seasons === 1 ? '' : 's'}</span>`);
  if (!isShow && d.runtime) chips.push(html`<span class="chip-g">${fmtRuntime(d.runtime)}</span>`);
  if (d.rating) chips.push(html`<span class="chip-g score" title="TMDB rating">★ ${d.rating.toFixed(1)}</span>`);
  for (const g of (d.genres || []).slice(0, 4)) chips.push(html`<span class="chip-g">${g}</span>`);
  const people = isShow ? d.creators : d.directors;
  const facts = [
    d.original_title && d.original_title !== d.title ? ['Original title', d.original_title] : null,
    people?.length ? [isShow ? 'Created by' : 'Directed by', people.join(', ')] : null,
    isShow && d.networks?.length ? ['Network', d.networks.join(', ')] : null,
    [d.when === 'soon' ? 'Coming' : 'Released', onDate(d.release_date)],
    // 1.30.0: the dates in this server's region, beside TMDB's first-anywhere date
    d.local_release?.cinema ? [`In cinemas (${d.local_release.country})`, onDate(d.local_release.cinema)] : null,
    d.local_release?.digital ? [`Digital (${d.local_release.country})`, onDate(d.local_release.digital)] : null,
  ].filter(Boolean);
  const cast = d.cast || [];
  mount(view(), html`${stageHtml(d.backdrop)}
    <article class="detail outnow-detail">
      <section class="d-hero">
        <div class="d-head">
          <h1 class="d-title">${d.title}</h1>
          ${d.tagline ? html`<p class="d-tagline">${d.tagline}</p>` : ''}
          <div class="chips">${chips}</div>
          ${d.overview ? html`<p class="d-overview">${d.overview}</p>` : ''}
          <div class="actions d-actions">
            ${d.on_server && d.item_id ? html`<a class="btn primary" href="#/item/${d.item_id}">${icon('play')}<span class="lbl">On the server</span></a>` : ''}
            ${d.trailer ? html`<button class="btn primary" id="outnow-trailer">${icon('film')}<span class="lbl">Trailer</span></button>` : ''}
            <button class="btn glass-btn ${d.in_watchlist ? 'on' : ''}" id="list-btn" title="My list">${icon(d.in_watchlist ? 'check' : 'plus')}<span class="lbl">My list</span></button>
            <button class="btn glass-btn ${d.watched ? 'on' : ''}" id="watched-btn" title="${d.watched ? 'Watched — mark as unwatched' : 'Mark as watched'}">${icon('eye')}<span class="lbl">${d.watched ? 'Watched' : 'Mark watched'}</span></button>
            <a class="btn glass-btn" href="${safeUrl(d.tmdb_url)}" target="_blank" rel="noopener noreferrer">${icon('external')}<span class="lbl">On TMDB</span></a>
            ${/^tt\d+$/.test(d.imdb_id || '') ? html`<a class="btn glass-btn" href="${safeUrl(`https://www.imdb.com/title/${d.imdb_id}/`)}" target="_blank" rel="noopener noreferrer">${icon('external')}<span class="lbl">On IMDb</span></a>` : ''}
            <button class="btn glass-btn icon" id="more-btn" aria-label="More actions">${raw('<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>')}</button>
          </div>
          ${d.owned ? html`<p class="outnow-owned">This is on your server now.</p>` : ''}
        </div>
      </section>
      ${cast.length ? html`<section class="glass d-panel"><h2>Cast</h2><div class="cast-row">${cast.map(c => html`
        <span class="face"><span class="ph">${c.name[0]}</span><span class="n">${c.name}</span><span class="c">${c.character || ''}</span></span>`)}</div></section>` : ''}
      <section class="glass d-panel d-info">
        <div class="card poster"><div class="frame">${d.poster ? html`<img loading="lazy" src="${img(d.poster, 342)}" alt="">` : genPoster(d)}</div></div>
        <div><div class="about-head"><h2>About</h2></div>
          <dl class="outnow-facts">${facts.map(([k, v]) => html`<dt>${k}</dt><dd>${v}</dd>`)}</dl></div>
      </section>
      ${outnowCredit()}
    </article>`);
  wireStage();
  $('#outnow-trailer')?.addEventListener('click', () => openTrailer(d.trailer));
  const base = `/api/outnow/${kind}/${tmdbId}`;
  $('#list-btn').addEventListener('click', async () => {
    const on = !d.in_watchlist;
    try {
      await api.post(`${base}/watchlist`, { on });
      d.in_watchlist = on;
      const b = $('#list-btn');
      b.classList.toggle('on', on);
      mount(b, html`${icon(on ? 'check' : 'plus')}<span class="lbl">My list</span>`);
      toast(on ? `Added ${d.title} to My list` : `Removed ${d.title} from My list`);
    } catch (ex) { toast(ex.message, 'error'); }
  });
  const setWatched = async (watched) => {
    try {
      await api.post(`${base}/watched`, { watched });
      toast(watched ? `Marked ${d.title} watched` : `Marked ${d.title} unwatched`);
      refreshView();
    } catch (ex) { toast(ex.message, 'error'); }
  };
  $('#watched-btn').addEventListener('click', () => setWatched(!d.watched));
  // The ⋮ menu a library title has: watched, and for an administrator the editor, Refresh Metadata and
  // Fix match — the same functions, sent to Out Now's copies of their endpoints by the id "movie-123".
  $('#more-btn').addEventListener('click', (e) => popMenu(e.currentTarget, [
    { label: d.watched ? 'Mark as unwatched' : 'Mark as watched', action: () => setWatched(!d.watched) },
    ...(state.user.is_admin ? adminItemMenu({ ...d, kind }) : []),
  ]));
}

export const views = { home, library, item, search, collection, person, mylist, guide, pick, outnow, outnowTitle };
