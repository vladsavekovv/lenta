// The search page (1.33.0). The matching is the server's (search.py); this draws what came back.
import { api } from './api.js';
import { state } from './app.js';
import { playTracks } from './music.js';
import { tvMode } from './tv.js';
import { $, cardFor, fmtRuntime, html, icon, img, landscapeCard, mount, nfx, posterCard, squareCard, wideArt } from './ui.js';

const view = () => $('#view');
const KINDS = [['', 'Everything'], ['movie', 'Films'], ['show', 'Shows'], ['album', 'Albums'], ['book', 'Audiobooks'], ['photoalbum', 'Photo albums']];
const FIRST = 60, MOST = 300;

// ---- recent searches: this browser's, for this person. Losing them loses nothing, so storage may fail.
const recentKey = () => `lenta.recent.${state.user?.id ?? 0}`;
function recent() {
  try { const r = JSON.parse(localStorage.getItem(recentKey()) || '[]'); return Array.isArray(r) ? r.filter(x => typeof x === 'string').slice(0, 8) : []; } catch { return []; }
}
function setRecent(list) { try { localStorage.setItem(recentKey(), JSON.stringify(list.slice(0, 8))); } catch { /* private window */ } }
function remember(term) {
  if (term.length > 1) setRecent([term, ...recent().filter(t => t.toLowerCase() !== term.toLowerCase())]);
}

const ROLE = { Actor: '', Director: 'Director', Creator: 'Creator', Writer: 'Writer', Music: 'Composer', Cinematography: 'Cinematographer', Producer: 'Producer', Editor: 'Editor' };
const personLink = (p) => html`<a class="person" href="#/person?name=${encodeURIComponent(p.name)}">
  ${p.profile ? html`<img loading="lazy" src="${img(p.profile, 185)}" alt="">` : html`<span class="ph">${p.name[0]}</span>`}
  <span><span class="n">${p.name}</span><span class="c">${ROLE[p.role] ? `${ROLE[p.role]} · ` : ''}${p.count} title${p.count === 1 ? '' : 's'}</span></span></a>`;

// The line under a title: its year, and why it is here when its name doesn't say.
// A topic that only repeats what was typed says nothing, so it is left out.
const tells = (m, said) => !!m && m.text.toLowerCase() !== said.toLowerCase();
function under(t, said) {
  const m = t.match;
  const why = !tells(m, said) ? '' : m.type === 'person' ? (m.role ? `${ROLE[m.role] || m.role}: ${m.text}` : m.text) : m.text;
  return [t.year, why].filter(Boolean).join(' · ');
}

function topResult(t) {
  const art = t.backdrop || t.thumb || t.poster;
  const go = t.play;
  const label = !go ? '' : go.action === 'resume' ? 'Resume' : go.action === 'rewatch' ? 'Watch again' : go.season != null ? `Play S${go.season}:E${go.episode}` : 'Play';
  const facts = [t.kind === 'show' ? 'Series' : 'Film', t.year, t.runtime ? fmtRuntime(t.runtime) : '', (t.genres || []).slice(0, 2).join(', ')].filter(Boolean);
  return html`<section class="s-top" aria-label="Top result">
    ${art ? html`<img class="s-top-art" src="${img(art, 1280)}" alt="">` : ''}
    <div class="s-top-body">
      ${t.logo ? html`<img class="s-top-logo" src="${img(t.logo, 500)}" alt="${t.title}">` : html`<h2>${t.title}</h2>`}
      <p class="s-top-facts">${facts.join(' · ')}${t.rating ? html` · <b>★ ${t.rating.toFixed(1)}</b>` : ''}</p>
      ${t.overview ? html`<p class="s-top-text">${t.overview}</p>` : ''}
      <div class="actions">${go ? html`<a class="btn primary" href="#/play/${go.item_id}">${icon('play')}${label}</a>` : ''}
        <a class="btn ghost" href="#/item/${t.id}">${icon('info')}More info</a></div></div></section>`;
}

const block = (title, body) => html`<section class="s-block"><h2 class="section-title">${title}</h2>${body}</section>`;
const shape = () => (wideArt() && !nfx() ? 'landscape' : 'poster');

export async function search(q) {
  let genre = q.get('genre') || '', kind = q.get('kind') || '', fresh = q.get('unwatched') === '1';
  let limit = FIRST, seq = 0, timer, last = null;
  mount(view(), html`<div class="page search-page">
    <div class="s-box">${icon('search')}
      <input class="search-input" id="sq" placeholder="Titles, people, genres, years" value="${q.get('q') || ''}" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" aria-label="Search">
      <button type="button" class="s-clear" id="sq-clear" aria-label="Clear" hidden>${icon('close')}</button></div>
    <div id="s-bar"></div><div id="results" aria-live="polite"></div></div>`);
  const input = $('#sq'), out = $('#results'), bar = $('#s-bar');
  const term = () => input.value.trim();
  // Ready to type at a computer. Not on a phone or a television, where that would put a keyboard over the page.
  if (!tvMode() && window.matchMedia('(hover: hover)').matches) {
    input.focus({ preventScroll: true });
    input.setSelectionRange(input.value.length, input.value.length);
  }

  const address = () => {
    const p = new URLSearchParams();
    if (term()) p.set('q', term());
    if (genre) p.set('genre', genre);
    if (kind) p.set('kind', kind);
    if (fresh) p.set('unwatched', '1');
    return p;
  };

  async function start(mine) {
    mount(bar, '');
    const mineRecent = recent();
    const draw = (r) => mount(out, html`
      ${mineRecent.length ? block('Recent searches', html`<div class="s-recent">${mineRecent.map(t => html`<button type="button" class="s-chip" data-recent="${t}">${icon('restart')}${t}</button>`)}
        <button type="button" class="s-chip quiet" data-forget>Clear</button></div>`) : ''}
      ${r?.genres.length ? block('Browse by genre', html`<div class="grid landscape s-genres">${r.genres.map(g => html`
        <a class="card genre-tile" href="#/search?genre=${encodeURIComponent(g.name)}" aria-label="${g.name}, ${g.count} titles">
          <div class="frame">${g.backdrop || g.poster ? html`<img loading="lazy" src="${img(g.backdrop || g.poster, 500)}" alt="">` : ''}
            <span class="genre-name">${g.name}</span><span class="genre-count">${g.count}</span></div></a>`)}</div>`) : ''}
      ${r?.people.length ? block('People you have most of', html`<div class="people-list">${r.people.map(personLink)}</div>`) : ''}`);
    let r = null;
    try { r = await api.get('/api/search/start'); } catch { /* the box still works without the suggestions */ }
    if (mine === seq) draw(r);
  }

  async function run() {
    const mine = ++seq, p = address();
    history.replaceState(history.state, '', `#/search${p.toString() ? `?${p}` : ''}`);
    $('#sq-clear').hidden = !input.value && !genre;
    if (!genre && term().length < 2) return start(mine);
    p.set('limit', limit);
    let r;
    try { r = await api.get(`/api/search?${p}`); } catch (ex) {
      if (mine === seq) mount(out, html`<div class="empty"><h3>The search didn't go through</h3><p>${ex.message}</p></div>`);
      return;
    }
    if (mine !== seq || !out.isConnected) return;
    last = r;
    const all = Object.values(r.kinds).reduce((a, b) => a + b, 0);
    const kinds = KINDS.filter(([k]) => !k || r.kinds[k]);
    const chips = kinds.length > 2 || kind || fresh || all > 3;
    mount(bar, html`${genre ? html`<h1 class="page-title s-genre">${genre}</h1>` : ''}
      ${r.corrected ? html`<p class="s-fixed">Showing results for <b>${r.corrected}</b></p>` : ''}
      ${chips ? html`<div class="s-chips" role="group" aria-label="Narrow the results">${kinds.length > 2 || kind ? kinds.map(([k, name]) => html`
        <button type="button" class="s-chip${k === kind ? ' on' : ''}" data-kind-chip="${k}" aria-pressed="${k === kind}">${name}<small>${k ? r.kinds[k] : all}</small></button>`) : ''}
        <button type="button" class="s-chip${fresh ? ' on' : ''}" data-fresh aria-pressed="${fresh}">${icon('eye')}Not watched yet</button></div>` : ''}`);
    const top = !kind && !fresh ? r.top : null;
    const only = (k) => r.titles.filter(t => t.kind === k);
    const video = r.titles.filter(t => (t.kind === 'movie' || t.kind === 'show') && t.id !== top?.id);
    const albums = only('album'), books = only('book'), photos = only('photoalbum');
    const rest = !kind && !fresh;                       // people, episodes … only while nothing is narrowed
    const nothing = !r.titles.length && !(rest && (r.episodes.length || r.tracks.length || r.people.length || r.channels.length));
    const shownKind = kind ? r.kinds[kind] || 0 : r.total;
    const people = rest && r.people.length ? block('People', html`<div class="people-list">${r.people.map(personLink)}</div>`) : '';
    // Someone searching for a person means the person: they go first when they are the better answer.
    const personFirst = !top && r.people.length && r.titles[0]?.match?.type === 'person';
    mount(out, html`
      ${nothing ? html`<div class="empty"><h3>${fresh ? 'Nothing here you haven\'t watched' : `Nothing matches "${term() || genre}"`}</h3>
        <p>${fresh || kind ? 'Take a filter off to see everything that matched.' : 'Try fewer words, or a genre, a year or an actor.'}</p></div>` : ''}
      ${top ? topResult(top) : ''}
      ${personFirst ? people : ''}
      ${video.length ? block(top ? 'More films and shows' : 'Films and shows', html`<div class="grid ${shape()}${video.some(t => tells(t.match, term())) ? ' s-why' : ''}">${video.map(i => posterCard(i, { captioned: true, sub: under(i, term()) }))}</div>`) : ''}
      ${personFirst ? '' : people}
      ${rest && r.channels.length ? block('Live TV', html`<div class="grid channel s-channels">${r.channels.map(c => cardFor(c))}</div>`) : ''}
      ${rest && r.episodes.length ? block('Episodes', html`<div class="grid landscape">${r.episodes.map(e => landscapeCard(e))}</div>`) : ''}
      ${books.length ? block('Audiobooks', html`<div class="grid square">${books.map(squareCard)}</div>`) : ''}
      ${albums.length ? block('Albums', html`<div class="grid square">${albums.map(squareCard)}</div>`) : ''}
      ${rest && r.tracks.length ? block('Songs', html`<table class="tracks"><tbody>${r.tracks.map((t, i) => html`
        <tr data-t="${i}"><td class="no">${icon('play')}</td><td>${t.title}<div style="font-size:13px;color:var(--muted)">${t.artist} · ${t.album_title}</div></td><td class="dur"></td></tr>`)}</tbody></table>`) : ''}
      ${photos.length ? block('Photo albums', html`<div class="grid landscape">${photos.map(a => landscapeCard(a))}</div>`) : ''}
      ${shownKind > r.titles.length && limit < MOST ? html`<div class="s-more"><button type="button" class="btn" data-more>Show ${shownKind > MOST ? 'more' : `all ${shownKind}`}</button></div>` : ''}`);
  }

  input.addEventListener('input', () => {
    genre = ''; limit = FIRST; clearTimeout(timer);
    $('#sq-clear').hidden = !input.value;
    timer = setTimeout(run, 180);
  });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { clearTimeout(timer); remember(term()); run(); if (nfx()) input.blur(); }
  });
  $('#sq-clear').addEventListener('click', () => { input.value = ''; genre = ''; kind = ''; fresh = false; limit = FIRST; input.focus(); run(); });
  bar.addEventListener('click', (e) => {
    const k = e.target.closest('[data-kind-chip]');
    if (k) kind = k.dataset.kindChip; else if (e.target.closest('[data-fresh]')) fresh = !fresh; else return;
    limit = FIRST; run();
  });
  out.addEventListener('click', (e) => {
    const r = e.target.closest('[data-recent]');
    if (r) { input.value = r.dataset.recent; run(); return; }
    if (e.target.closest('[data-forget]')) { setRecent([]); run(); return; }
    if (e.target.closest('[data-more]')) { limit = MOST; run(); return; }
    if (e.target.closest('a[href]')) remember(term());          // a search that led somewhere is worth keeping
    const tr = e.target.closest('tr[data-t]');
    if (tr && last) {
      remember(term());
      playTracks(last.tracks.map(t => ({ id: t.id, title: t.title, artist: t.artist, album: t.album_title, cover: null, albumId: t.parent_id })), Number(tr.dataset.t));
    }
  });
  run();
}
