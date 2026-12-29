// Administrative dashboard: overview, libraries, users, metadata fixes, settings, logs.
import { api } from './api.js';
import { renderLiveTv } from './livetv.js';
import { renderStreaming } from './streaming.js';
import { adminBase, isOutnowId, openEditor, refreshMetadata } from './editor.js';
import { state, loadLibraries, refreshView, renderRail, THEMES } from './app.js';
import {
  $, confirmDialog, esc, fmtAgo, fmtBytes, fmtTime, html, icon, img, KIND_ICON, modal, mount, popMenu, raw, toast,
} from './ui.js';
import { blockLayout, layoutBar, layoutButtons, pageLayout } from './layout.js';

// The Dashboard and Settings tabs: blocks you can fold, move and resize (layout.js), a layout per page and user
const layoutPref = (key, page = null) => {
  if (!page) return {
    value: state.prefs?.[key] || '',
    save: async (value) => { await api.put('/api/me/prefs', { [key]: value }); state.prefs[key] = value; },
  };
  const pl = pageLayout(state.prefs?.[key], page);          // one saved arrangement per Settings page
  return {
    value: pl.value,
    save: async (value) => { const all = pageLayout(state.prefs?.[key], page).merge(value); await api.put('/api/me/prefs', { [key]: all }); state.prefs[key] = all; },
  };
};

const KIND_NAMES = { movies: 'Movies', shows: 'TV shows', music: 'Music', audiobooks: 'Audiobooks', photos: 'Photos', livetv: 'Live TV' };
let pollTimer = null;

// Settings pages made of the server settings blocks (one form; Save saves them all)
const SETTINGS_PAGES = {
  general: ['general'], network: ['http-and-https'], scanning: ['scanning'], 'metadata-sources': ['metadata'],
  artwork: ['artwork-sources'], 'about-panel': ['about-panel-extras'], transcoding: ['transcoding'],
  trailers: ['trailers', 'theme-music'], subtitles: ['online-subtitles'], previews: ['seek-bar-previews', 'intro-detection'],
};

/** An administrator's page inside Settings (settings-shell.js). */
export async function renderAdminPage(page, body, q = new URLSearchParams()) {
  clearInterval(pollTimer);
  if (!state.user?.is_admin) { location.hash = '#/settings'; return; }
  const here = location.hash.split('?')[0];
  const stop = () => { if (location.hash.split('?')[0] !== here) { clearInterval(pollTimer); window.removeEventListener('hashchange', stop); } };
  window.addEventListener('hashchange', stop);
  if (page === 'dashboard') return dashboard(body);
  if (page === 'libraries') return libraries(body);
  if (page === 'library-sections') return librarySections(body);
  if (page === 'users') return users(body);
  if (page === 'assistants') return assistants(body);
  if (page === 'fix-matches') return metadata(body, q);
  if (page === 'logs') return logs(body);
  if (page === 'livetv') return renderLiveTv(body);
  if (page === 'streaming') return renderStreaming(body);
  return settings(body, SETTINGS_PAGES[page] ? page : 'general');
}

// ---------------------------------------------------------------- library sections
/** Which libraries carry a row of genre tiles above their grid, and which genres are on it.
 *
 * A genre tile is a shortcut into the part of a shelf you are actually in the mood for: open it and
 * you get that genre with the best-rated titles first.
 *
 * Two ways to fill the row, and the second is why this page has a dialog. **The most common** genres
 * describe the shelf — the row says what the library is mostly made of, and it follows the library as
 * it grows, which is the right default and all 1.20.0 could do. **The ones he chooses** are something
 * else: a curated row, in his order, with no floor and no count, because the row is then the list. The
 * dialog is the only place that distinction is made; everything downstream just reads the result.
 *
 * Server-wide and set here, for the same reason the Home screen's shape belongs to whoever set LENTA
 * up: a library is one shelf for the whole house.
 */
// Kinds whose titles carry genres. Matches `api_library.GENRE_TILE_KINDS`, which is the authority —
// a library of any other kind is answered with no genres whatever is stored for it.
const GENRE_TILE_KINDS = ['movies', 'shows', 'music', 'audiobooks'];
const GENRE_TILES_MAX = 24;

async function librarySections(body) {
  const draw = async () => {
    const [libs, settings] = await Promise.all([
      api.get('/api/admin/libraries'),
      api.get('/api/admin/settings'),
    ]);
    let stored = {};
    try { stored = JSON.parse(settings.library_sections || '{}') || {}; } catch { stored = {}; }
    // A photo album has no genres and a live TV library has channels rather than titles, so neither is
    // offered a row. Live TV was offered one until 1.20.2, which it could never have shown.
    const eligible = libs.filter(l => GENRE_TILE_KINDS.includes(l.kind));

    // One shape in hand for every library, whichever of the two is stored: `{ on, count, genres }`.
    // A plain number is 1.20.0's automatic row; an object may name the genres in the order he wants
    // them. Writing always sends the object, so the older shape is read and then left behind.
    const cfg = {};
    eligible.forEach((l) => {
      const v = stored[String(l.id)];
      const o = v && typeof v === 'object' ? v : {};
      const names = Array.isArray(o.genres) ? o.genres.filter(g => typeof g === 'string' && g.trim()) : [];
      const n = Number(typeof v === 'object' ? o.count : v) || 0;
      cfg[l.id] = { on: !!(names.length || n), count: Math.min(GENRE_TILES_MAX, n || 12), genres: names };
    });
    const available = {};                           // library id -> [{ name, count }], filled in below

    const summary = (l) => {
      const c = cfg[l.id];
      if (!c.on) return 'No row';
      if (!c.genres.length) return `The ${c.count} most common`;
      return `${c.genres.length} chosen: ${c.genres.join(', ')}`;
    };
    const redrawRow = (l) => {
      const cell = body.querySelector(`[data-choice="${l.id}"]`);
      if (cell) cell.textContent = summary(l);
      const btn = body.querySelector(`[data-pick="${l.id}"]`);
      if (btn) btn.disabled = !cfg[l.id].on;
    };

    mount(body, html`
      <p class="lead" style="margin-bottom:18px">A library can show a row of <b>genre tiles</b> above its
        grid, and opening one shows that genre with the <b>best rated first</b>. Leave it on the most
        common genres, or choose exactly which to show and in what order. Everyone who can see the
        library sees the same row.</p>
      ${eligible.length ? html`<div class="table-wrap"><table class="table">
        <thead><tr><th>Library</th><th>Genres available</th><th>Show the row</th><th>Which genres</th></tr></thead><tbody>
        ${eligible.map(l => html`<tr>
          <td><div style="display:flex;gap:10px;align-items:center;font-weight:600"><span style="width:20px;color:var(--accent)">${icon(KIND_ICON[l.kind])}</span>${l.name}</div>
            <div class="sub">${KIND_NAMES[l.kind]}</div></td>
          <td class="sub" data-genres="${l.id}">…</td>
          <td><label class="check"><input type="checkbox" data-on="${l.id}" ${cfg[l.id].on ? raw('checked') : ''}><span>On</span></label></td>
          <td><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <button class="btn small" data-pick="${l.id}" ${cfg[l.id].on ? '' : raw('disabled')}>Choose…</button>
            <span class="sub" data-choice="${l.id}">${summary(l)}</span></div></td></tr>`)}</tbody></table></div>`
      : html`<div class="empty"><h3>No libraries to show a row in</h3>
          <p>Make a movie, TV, music or audiobook library first — a photo library has no genres, and a
            live TV library has channels rather than titles.</p></div>`}
      <div class="actions" style="margin-top:20px"><button class="btn primary" id="ls-save">Save changes</button>
        <span class="sub" id="ls-note"></span></div>`);

    // What genres each library actually has, so neither the table nor the dialog is choosing blind.
    // Fetched after the table is drawn rather than before it: the page should not wait on it, and the
    // Choose button says so if it is pressed first.
    eligible.forEach(async (l) => {
      const cell = body.querySelector(`[data-genres="${l.id}"]`);
      try {
        const gs = await api.get(`/api/libraries/${l.id}/genres`);
        available[l.id] = gs;
        if (cell?.isConnected) {
          cell.textContent = gs.length
            ? `${gs.length} genres · most common: ${gs.slice(0, 3).map(g => g.name).join(', ')}`
            : 'none yet — scan the library first';
        }
      } catch { if (cell?.isConnected) cell.textContent = ''; }
    });

    body.querySelectorAll('[data-on]').forEach(cb => cb.addEventListener('change', () => {
      const l = eligible.find(x => String(x.id) === cb.dataset.on);
      cfg[l.id].on = cb.checked;
      redrawRow(l);
    }));

    // ---- choosing and ordering the genres for one library
    const pick = (l) => {
      const all = available[l.id];
      if (!all) return toast('Still reading that library’s genres — try again in a moment');
      if (!all.length) return toast('That library has no genres yet — scan it first', 'error');
      const c = cfg[l.id];
      let mode = c.genres.length ? 'chosen' : 'common';
      let chosen = c.genres.slice();
      const countOf = (name) => (all.find(g => g.name === name) || {}).count;

      const m = modal(html`<h2>Genre tiles — ${l.name}</h2>
        <div class="field"><label class="check"><input type="radio" name="gt-mode" value="common" ${mode === 'common' ? raw('checked') : ''}>
          <span>The most common genres in this library</span></label>
          <label class="check"><input type="radio" name="gt-mode" value="chosen" ${mode === 'chosen' ? raw('checked') : ''}>
            <span>The ones I choose, in my order</span></label></div>
        <div class="field" id="gt-common-f"><label for="gt-count">How many tiles</label>
          <select class="input" id="gt-count" style="max-width:120px">
            ${[6, 8, 10, 12, 16, 20, 24].map(n => html`<option value="${n}" ${n === c.count ? raw('selected') : ''}>${n}</option>`)}</select></div>
        <div class="field" id="gt-chosen-f">
          <label>Shown in this order</label>
          <ol class="sec-order" id="gt-list"></ol>
          <div class="sec-actions"><select class="input" id="gt-add" style="max-width:260px"></select>
            <button type="button" class="btn" id="gt-add-btn">${icon('plus')}Add</button></div>
          <span class="hint">Up to ${GENRE_TILES_MAX}. A genre with nothing in it is left out of the row
            rather than shown empty.</span>
        </div>
        <div class="foot"><button type="button" class="btn" data-close>Cancel</button>
          <button type="button" class="btn primary" id="gt-done">Done</button></div>`, { wide: true });

      const list = m.box.querySelector('#gt-list');
      const addSel = m.box.querySelector('#gt-add');
      const renderList = () => {
        mount(list, chosen.length ? html`${chosen.map((name, i) => html`<li class="sec-item" data-genre="${name}">
          <span class="sec-grip" aria-hidden="true">${icon('grip')}</span>
          <span class="sec-name"><b>${name}</b><small>${countOf(name) === undefined ? 'not in this library any more'
            : `${countOf(name)} ${countOf(name) === 1 ? 'title' : 'titles'}`}</small></span>
          <button type="button" class="sec-btn" data-move="-1" ${i === 0 ? raw('disabled') : ''} aria-label="Move ${name} up">${icon('chevron-up')}</button>
          <button type="button" class="sec-btn" data-move="1" ${i === chosen.length - 1 ? raw('disabled') : ''} aria-label="Move ${name} down">${icon('chevron-down')}</button>
          <button type="button" class="sec-btn" data-remove aria-label="Remove ${name}">${icon('close')}</button></li>`)}`
          : html`<li class="sec-empty">Nothing chosen yet — add a genre below.</li>`);
        const left = all.filter(g => !chosen.includes(g.name));
        mount(addSel, html`${left.map(g => html`<option value="${g.name}">${g.name} · ${g.count} ${g.count === 1 ? 'title' : 'titles'}</option>`)}`);
        addSel.disabled = !left.length || chosen.length >= GENRE_TILES_MAX;
        m.box.querySelector('#gt-add-btn').disabled = addSel.disabled;
      };
      const showMode = () => {
        m.box.querySelector('#gt-common-f').hidden = mode !== 'common';
        m.box.querySelector('#gt-chosen-f').hidden = mode !== 'chosen';
      };
      renderList();
      showMode();

      m.box.querySelectorAll('[name="gt-mode"]').forEach(r => r.addEventListener('change', () => {
        mode = r.value;
        showMode();
      }));
      m.box.querySelector('#gt-add-btn').addEventListener('click', () => {
        const name = addSel.value;
        if (name && !chosen.includes(name) && chosen.length < GENRE_TILES_MAX) { chosen.push(name); renderList(); }
      });
      list.addEventListener('click', (e) => {
        const li = e.target.closest('li[data-genre]');
        if (!li) return;
        const i = chosen.indexOf(li.dataset.genre);
        if (i < 0) return;
        if (e.target.closest('[data-remove]')) chosen.splice(i, 1);
        else {
          const dir = Number(e.target.closest('[data-move]')?.dataset.move || 0);
          const j = i + dir;
          if (!dir || j < 0 || j >= chosen.length) return;
          chosen.splice(j, 0, chosen.splice(i, 1)[0]);
        }
        renderList();
      });
      m.box.querySelector('#gt-done').addEventListener('click', () => {
        // "Most common" is stored as no list at all, so the row keeps following the library as it
        // grows. An empty chosen list would mean no tiles, which is what the On switch is for — so it
        // falls back to the automatic row rather than silently showing nothing.
        c.count = Number(m.box.querySelector('#gt-count').value) || 12;
        c.genres = mode === 'chosen' ? chosen.slice() : [];
        if (mode === 'chosen' && !chosen.length) toast('Nothing chosen — showing the most common instead');
        redrawRow(l);
        m.close();
      });
    };
    body.querySelectorAll('[data-pick]').forEach(btn => btn.addEventListener('click', () => {
      pick(eligible.find(x => String(x.id) === btn.dataset.pick));
    }));

    body.querySelector('#ls-save')?.addEventListener('click', async (e) => {
      const out = {};
      eligible.forEach((l) => {
        const c = cfg[l.id];
        if (!c.on) return;
        out[l.id] = c.genres.length ? { count: c.genres.length, genres: c.genres } : { count: c.count };
      });
      // The button is taken hold of here, not read back out of the event later: `e.currentTarget` is
      // only set while the event is being dispatched, and after the first `await` it is null. Written
      // the other way round in 1.20.0, the `finally` threw — so the save went through, nothing was
      // said, and **Save stayed greyed until you left the page and came back**. Every other handler in
      // this file captures the button first; this one now does too.
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        await api.put('/api/admin/settings', { library_sections: JSON.stringify(out) });
        toast(Object.keys(out).length ? 'Saved — open a library to see the row' : 'Saved — no genre rows');
      } catch (ex) {
        toast(ex.message || 'Not saved', 'error');
      } finally {
        btn.disabled = false;
      }
    });
  };
  await draw();
}

// ---------------------------------------------------------------- dashboard
async function dashboard(body) {
  let lay = null;
  const draw = async () => {
    let o;
    try { o = await api.get('/api/admin/overview'); } catch { return; }
    if (!body.isConnected) { clearInterval(pollTimer); return; }
    const c = o.counts;
    const scan = o.scan;
    const hw = o.hardware;
    const hwName = { nvenc: 'NVIDIA NVENC', qsv: 'Intel Quick Sync', vaapi: 'VA-API', none: 'Software (x264)' }[hw.accel] || hw.accel;
    if (lay?.editing()) return;               // while the blocks are being arranged they stay as they are
    const markup = html`<div class="panels" id="dash-panels">
      <div data-panel="now" class="panel wide"><h3>Playing now</h3>
        ${o.now_playing.length ? o.now_playing.map(n => {
          const pct = n.duration ? n.position / n.duration * 100 : 0;
          const session = o.sessions.find(s => s.item_id === n.item_id && s.user === n.user && s.running);
          return html`<div class="np"><span class="pill ${n.mode === 'transcode' ? 'accent' : 'green'}" style="text-align:center">${{ direct: 'Direct', remux: 'Stream', transcode: 'Convert' }[n.mode] || n.mode || 'Play'}</span>
            <div><div style="font-weight:600">${n.title}</div>
              <div class="who">${n.user} · ${n.state === 'paused' ? 'paused' : 'playing'} · ${fmtTime(n.position)} of ${fmtTime(n.duration)}${n.quality && n.quality !== 'original' ? ` · ${n.quality}` : ''}${session?.speed ? ` · FFmpeg ${session.speed}` : ''}</div>
              <div class="meter"><i style="width:${pct.toFixed(1)}%"></i></div></div></div>`;
        }) : html`<p style="color:var(--muted);margin:0">Nobody is watching right now.</p>`}</div>

      <div data-panel="library" class="panel"><h3>Library</h3><div class="stat-line">
        <div><strong>${c.movie || 0}</strong><span>Movies</span></div>
        <div><strong>${c.show || 0}</strong><span>Shows</span></div>
        <div><strong>${c.episode || 0}</strong><span>Episodes</span></div>
        <div><strong>${c.album || 0}</strong><span>Albums</span></div>
        <div><strong>${c.track || 0}</strong><span>Tracks</span></div>
        <div><strong>${c.photo || 0}</strong><span>Photos</span></div></div>
        <p style="color:var(--muted);font-size:14px;margin:16px 0 0">${fmtBytes(o.media_size)} of media across ${o.libraries} librar${o.libraries === 1 ? 'y' : 'ies'} · ${o.users} user${o.users === 1 ? '' : 's'}</p></div>

      <div data-panel="scan" class="panel"><h3>Library scan</h3>
        ${scan.running ? html`${(scan.scans?.length ? scan.scans : [scan]).map(sc => html`<div class="scan-one">
            <div>${sc.library} — ${sc.phase}</div>
            <div class="meter"><i style="width:${sc.total ? (sc.done / sc.total * 100).toFixed(1) : 2}%"></i></div>
            <div style="font-size:13px;color:var(--muted)">${sc.done} of ${sc.total}${scan.queued.includes(sc.library_id) ? ' · another scan of it waiting' : ''}</div></div>`)}
            ${(scan.scans?.length || 0) > 1 ? html`<div style="font-size:13px;color:var(--muted)">${scan.scans.length} libraries scanning side by side</div>` : ''}`
          : html`<div style="color:var(--muted)">Idle${scan.finished ? ` · last finished ${fmtAgo(scan.finished)}` : ''}</div>
            ${scan.message ? html`<div style="font-size:14px;margin-top:6px">${scan.message}</div>` : ''}`}
        ${o.trailers?.titles ? html`<div style="font-size:13px;color:var(--muted);margin-top:10px">Trailers indexed: ${o.trailers.with_trailer} of ${o.trailers.titles} titles have one${o.trailers.files ? ` · ${o.trailers.files} your files` : ''}${o.trailers.apple_enabled ? ` · ${o.trailers.apple} from Apple` : ''}${o.trailers.kinocheck_enabled ? ` · ${o.trailers.kinocheck} from KinoCheck (${o.trailers.kinocheck_usage.today} of ${o.trailers.kinocheck_usage.limit} lookups today)` : ''}${o.trailers.running ? ` · looking up ${o.trailers.done} of ${o.trailers.total}` : ''}${o.trailers.apple_error ? html`<br><span style="color:var(--muted)">Apple trailers: ${o.trailers.apple_error}</span>` : ''}${o.trailers.kinocheck_error ? html`<br><span style="color:var(--red)">KinoCheck: ${o.trailers.kinocheck_error}</span>` : ''}</div>` : ''}
        ${o.watcher?.enabled ? html`<div style="font-size:13px;color:var(--muted);margin-top:4px">Watching ${o.watcher.folders} folders for new media${o.watcher.waiting ? ` · ${o.watcher.waiting} copy in progress, scanned when it finishes` : ''}</div>` : ''}
        ${o.intros?.enabled && o.intros.episodes ? html`<div style="font-size:13px;color:var(--muted);margin-top:4px">Intros: found in ${o.intros.found} of ${o.intros.checked} episodes checked (${o.intros.episodes} in all)${o.intros.running && o.intros.total ? (o.intros.paused ? ' · paused while someone is watching' : ` · looking at season ${o.intros.done + 1} of ${o.intros.total}`) : ''}</div>` : ''}
        ${o.trickplay?.enabled && o.trickplay.videos ? html`<div style="font-size:13px;color:var(--muted);margin-top:4px">Seek-bar previews: ${o.trickplay.ready} of ${o.trickplay.videos} videos${o.trickplay.running && o.trickplay.total ? (o.trickplay.paused ? ' · paused while someone is watching' : ` · making ${o.trickplay.done + 1} of ${o.trickplay.total}`) : ''}</div>` : ''}
        ${o.about?.titles ? html`<div style="font-size:13px;color:var(--muted);margin-top:4px">About panels: ${o.about.wiki} with a Wikipedia summary${o.about.omdb_enabled ? ` · ${o.about.omdb} with IMDb / Rotten Tomatoes ratings (${o.about.omdb_used_today} OMDb lookups today)` : ''}${o.about.running && o.about.phase ? ` · updating ${{ details: 'TMDB details', wikipedia: 'Wikipedia', omdb: 'ratings' }[o.about.phase]} ${o.about.done} of ${o.about.total}` : ''}</div>` : ''}
        <div class="actions" style="margin-top:16px"><button class="btn small" id="scan-all">${icon('refresh')}Scan all libraries</button></div></div>

      <div data-panel="transcoding" class="panel"><h3>Transcoding</h3>
        <div style="font-size:15px"><b>${hwName}</b> <span class="pill ${hw.accel === 'none' ? '' : 'green'}">${hw.encoder}</span></div>
        <div style="font-size:14px;color:var(--muted);margin-top:8px">Working hardware: ${hw.available.length ? hw.available.join(', ') : 'none found'}${hw.accel === 'nvenc' ? ` · full GPU pipeline: ${hw.scale_cuda ? 'yes' : 'no'}` : ''} · HDR tone mapping: ${hw.accel === 'nvenc' && hw.tonemap_cuda ? 'GPU' : hw.tonemap ? 'CPU' : 'not available'}</div>
        <div style="font-size:13px;color:var(--faint);margin-top:6px">FFmpeg ${o.ffmpeg}</div>
        ${o.sessions.length ? html`<div class="table-wrap" style="margin-top:14px"><table class="table"><thead><tr><th>Stream</th><th>Mode</th><th>Speed</th><th></th></tr></thead><tbody>
          ${o.sessions.map(s => html`<tr><td>${s.title}<div class="sub">${s.user} · ${s.quality}${s.paused ? ' · paused (ahead)' : ''}${s.error ? ' · failed' : ''}</div></td>
            <td>${s.mode}<div class="sub">${s.pipeline || s.encoder}</div></td><td>${s.speed || '—'}</td>
            <td class="right"><button class="btn small danger" data-kill="${s.id}">Stop</button></td></tr>`)}</tbody></table></div>`
          : html`<p style="font-size:14px;color:var(--muted);margin:14px 0 0">No conversions running.</p>`}</div>

      <div data-panel="storage" class="panel"><h3>Storage</h3>${o.storage.length ? o.storage.map(s => s.missing
          ? html`<div style="margin-bottom:14px"><div>${s.path}</div><div class="pill red">Not reachable — is the drive or share mounted?</div></div>`
          : html`<div style="margin-bottom:14px"><div style="font-size:14px;word-break:break-all">${s.path}</div>
            <div class="meter"><i style="width:${(s.used / s.total * 100).toFixed(1)}%"></i></div>
            <div style="font-size:13px;color:var(--muted)">${fmtBytes(s.free)} free of ${fmtBytes(s.total)}</div></div>`)
        : html`<p style="color:var(--muted);margin:0">Add a library to see disk usage.</p>`}</div>

      <div data-panel="server" class="panel"><h3>Server</h3><dl class="facts">
        <dt>Version</dt><dd>${o.version}</dd><dt>Running for</dt><dd>${fmtTime(o.uptime)}</dd>
        <dt>Data folder</dt><dd style="word-break:break-all">${o.data_dir}
          ${o.data_free != null ? html`<span style="color:var(--muted)"> · ${fmtBytes(o.data_free)} free</span>` : ''}
          <div style="margin-top:6px;font-size:12px;color:var(--faint)">Change it on the server with
            <code style="user-select:all">sudo /opt/lenta/deploy/set-data-dir.sh /new/path</code></div></dd>
        ${o.transcode_dir && !o.transcode_dir.startsWith(o.data_dir + '/') ? html`<dt>Transcoding</dt><dd style="word-break:break-all">${o.transcode_dir}</dd>` : ''}
        <dt>API</dt><dd><a href="/api/docs" target="_blank" style="color:var(--accent)">/api/docs</a></dd></dl></div>
    </div>`;
    const live = body.querySelector('#dash-panels');
    if (!live) {
      mount(body, html`<div class="lay-head">${layoutButtons()}</div>${layoutBar()}${markup}`);
      lay = blockLayout({ root: body, canvas: body.querySelector('#dash-panels'), ...layoutPref('admin_dashboard_layout') });
    } else {
      // every few seconds: new contents into the same blocks, so their place, size and folding stay
      const fresh = document.createElement('div');
      mount(fresh, markup);
      fresh.querySelectorAll('.panel[data-panel]').forEach((np) => {
        live.querySelector(`.panel[data-panel="${np.dataset.panel}"]`)?.replaceChildren(...np.childNodes);
      });
      lay.refresh();
    }
    $('#scan-all')?.addEventListener('click', async () => { await api.post('/api/admin/scan'); toast('Scanning all libraries'); draw(); });
    body.querySelectorAll('[data-kill]').forEach(b => b.addEventListener('click', async () => {
      await api.del(`/api/admin/sessions/${b.dataset.kill}`); toast('Stream stopped'); draw();
    }));
  };
  await draw();
  pollTimer = setInterval(draw, 3000);
}

// ---------------------------------------------------------------- libraries
async function libraries(body) {
  const draw = async () => {
    const libs = await api.get('/api/admin/libraries');
    clearTimeout(libraries.timer);   // refresh while something is scanning or waiting
    if (libs.some(l => l.status.state !== 'idle')) libraries.timer = setTimeout(() => body.isConnected && draw(), 3000);
    mount(body, html`
      <div class="actions" style="margin-bottom:22px"><button class="btn primary" id="add-lib">${icon('plus')}Add library</button></div>
      ${libs.length ? html`<div class="table-wrap"><table class="table"><thead><tr><th>Library</th><th>Folders</th><th>Contents</th><th>Last scan</th><th></th></tr></thead><tbody>
        ${libs.map(l => html`<tr>
          <td><div style="display:flex;gap:10px;align-items:center;font-weight:600"><span style="width:20px;color:var(--accent)">${icon(KIND_ICON[l.kind])}</span>${l.name}</div><div class="sub">${KIND_NAMES[l.kind]}</div></td>
          <td>${l.paths.map(p => html`<div class="mono" style="word-break:break-all">${p}</div>`)}</td>
          <td>${l.count} ${{ movies: 'movies', shows: 'shows', music: 'albums', audiobooks: 'books', photos: 'albums' }[l.kind]}<div class="sub">${l.files} files · ${fmtBytes(l.size)}</div>
            ${l.unmatched ? html`<a class="pill accent" href="#/settings/fix-matches?library=${l.id}">${l.unmatched} without metadata</a>` : ''}</td>
          <td>${l.status.state === 'scanning' ? html`<b style="color:var(--accent)">Scanning</b><div class="sub">${l.status.phase}${l.status.total ? ` · ${l.status.done} of ${l.status.total}` : ''}</div>`
            : l.status.state === 'queued' ? html`<b>Waiting</b><div class="sub">after this library's current scan</div>` : fmtAgo(l.last_scan)}
            ${l.report && l.report.ok === false ? html`<div class="scan-problem">Scan failed: ${l.report.error}</div>` : ''}
            ${l.report && l.status.state === 'idle' && l.report.ok && !l.report.found ? html`<div class="scan-problem">No ${{ music: 'audio', audiobooks: 'audio', photos: 'photo' }[l.kind] || 'video'} files found in these folders</div>` : ''}
            ${(l.report?.problems || []).slice(0, 3).map(p => html`<div class="scan-problem">${p}</div>`)}</td>
          <td class="right"><button class="btn small" data-scan="${l.id}">Scan</button>
            ${['movies', 'shows', 'audiobooks'].includes(l.kind) ? html`<button class="btn small" data-refresh="${l.id}" title="Fetch metadata again for every title">Refresh metadata</button>` : ''}
            <button class="btn small icon" data-edit="${l.id}" aria-label="Edit" title="Edit: name, folders, type">${icon('edit')}</button>
            <button class="btn small icon danger" data-del="${l.id}" aria-label="Remove">${icon('trash')}</button></td></tr>`)}</tbody></table></div>`
      : html`<div class="empty"><h3>No libraries yet</h3><p>A library is a folder of one kind of media. Make one for movies, one for TV shows, and so on.
          LENTA scans it, matches titles online and keeps it up to date.</p></div>`}`);
    $('#add-lib').addEventListener('click', () => libraryDialog(null, draw));
    body.querySelectorAll('[data-scan]').forEach(b => b.addEventListener('click', async () => {
      await api.post(`/api/admin/libraries/${b.dataset.scan}/scan`); toast('Scan started. Progress is on the Dashboard.');
    }));
    body.querySelectorAll('[data-refresh]').forEach(b => b.addEventListener('click', async () => {
      await api.post(`/api/admin/libraries/${b.dataset.refresh}/scan?refresh=1`); toast('Refreshing metadata for this library');
    }));
    body.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => libraryDialog(libs.find(l => l.id === Number(b.dataset.edit)), draw)));
    body.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      const l = libs.find(x => x.id === Number(b.dataset.del));
      if (!await confirmDialog(`Remove ${l.name}?`, 'LENTA forgets this library and its watch history. Your files on disk are not touched.', 'Remove library', true)) return;
      await api.del(`/api/admin/libraries/${l.id}`);
      toast(`Removed ${l.name}`);
      await loadLibraries(); draw();
    }));
  };
  await draw();
}

// a music library can become an audiobook library and back (the same files, read another way)
const AUDIO_KINDS = ['music', 'audiobooks'];
const switchable = (from, to) => from === to || (AUDIO_KINDS.includes(from) && AUDIO_KINDS.includes(to));

function libraryDialog(lib, done) {
  let paths = lib ? [...lib.paths] : [];
  const m = modal(html`<h2>${lib ? `Edit ${lib.name}` : 'Add library'}</h2>
    <form id="libform">
      <div class="field"><span class="label">Type</span><div class="kinds">${Object.entries(KIND_NAMES).map(([k, n]) => html`
        <label>${icon(KIND_ICON[k])}<input type="radio" name="kind" value="${k}" ${(lib ? lib.kind === k : k === 'movies') ? raw('checked') : ''} ${lib && !switchable(lib.kind, k) ? raw('disabled') : ''}>${n}</label>`)}</div>
        ${lib && AUDIO_KINDS.includes(lib.kind) ? html`<span class="hint">Music and Audiobooks can be swapped: the files are read again the other way.</span>` : ''}</div>
      <div class="field"><label for="lname">Name</label><input class="input" id="lname" value="${lib?.name || ''}" placeholder="Movies" required></div>
      <div class="field" id="folders-field"><span class="label">Folders</span><div class="chips" id="chips"></div>
        <div style="display:flex;gap:8px"><input class="input mono" id="lpath" placeholder="/mnt/media/movies"><button type="button" class="btn" id="browse">${icon('folder')}Browse</button></div>
        <span class="hint">Folders on the server. A NAS share must be mounted on the server first (for example under /mnt).</span></div>
      <p class="hint" id="livetv-hint" hidden>Live TV has no folders: its channels come from the USB tuners LENTA finds and
        from the playlists you add, in <a href="#/settings/livetv">Settings › Live TV</a>.</p>
      <p class="error-text" id="lerr"></p>
      <div class="foot"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary">${lib ? 'Save and scan' : 'Add and scan'}</button></div>
    </form>`, { wide: true });
  const box = m.box;
  const chips = () => mount(box.querySelector('#chips'), paths.map((p, i) => html`<span class="chip mono">${p}<button type="button" data-rm="${i}" aria-label="Remove folder">${icon('close')}</button></span>`));
  chips();
  box.querySelector('#chips').addEventListener('click', (e) => { const b = e.target.closest('[data-rm]'); if (b) { paths.splice(Number(b.dataset.rm), 1); chips(); } });
  box.querySelector('input[name=kind]:checked')?.addEventListener('change', () => {});
  const foldersFor = (kind) => {
    box.querySelector('#folders-field').hidden = kind === 'livetv';
    box.querySelector('#livetv-hint').hidden = kind !== 'livetv';
  };
  box.querySelectorAll('input[name=kind]').forEach(r => r.addEventListener('change', () => {
    const name = box.querySelector('#lname');
    if (!name.value || Object.values(KIND_NAMES).includes(name.value)) name.value = KIND_NAMES[r.value];
    foldersFor(r.value);
  }));
  foldersFor(box.querySelector('input[name=kind]:checked')?.value || 'movies');
  if (!lib) box.querySelector('#lname').value = 'Movies';
  const addTyped = () => { const v = box.querySelector('#lpath').value.trim(); if (v && !paths.includes(v)) { paths.push(v); chips(); } box.querySelector('#lpath').value = ''; };
  box.querySelector('#lpath').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addTyped(); } });
  box.querySelector('#browse').addEventListener('click', () => folderPicker(box.querySelector('#lpath').value || '/', (p) => { if (!paths.includes(p)) paths.push(p); chips(); }));
  box.querySelector('#libform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const kind = box.querySelector('input[name=kind]:checked').value;
    if (kind !== 'livetv') addTyped();
    else paths = [];
    if (lib && kind !== lib.kind && !(await confirmDialog(`Change ${lib.name} to ${KIND_NAMES[kind]}?`,
      `Its files are read again as ${kind === 'audiobooks' ? 'audiobooks (books, authors, chapters)' : 'music (albums, artists, songs)'}. `
      + 'Listening progress and changes made by hand in this library start over.', 'Change and scan'))) return;
    try {
      const payload = { name: box.querySelector('#lname').value, kind, paths };
      if (lib) await api.put(`/api/admin/libraries/${lib.id}`, payload);
      else await api.post('/api/admin/libraries', payload);
      m.close();
      toast(lib ? 'Library saved. Scanning now.' : 'Library added. Scanning now — titles appear as they are read.');
      await loadLibraries();
      done();
    } catch (ex) { box.querySelector('#lerr').textContent = ex.message; }
  });
}

function folderPicker(start, onPick) {
  const m = modal(html`<h2>Choose a folder</h2><div id="fp"></div>
    <div class="foot"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fp-ok">Use this folder</button></div>`, { wide: true });
  let current = start;
  const go = async (path) => {
    let r;
    try { r = await api.get(`/api/admin/browse?path=${encodeURIComponent(path)}`); }
    catch (ex) { if (path !== '/') return go('/'); toast(ex.message, 'error'); return; }
    current = r.path;
    mount(m.box.querySelector('#fp'), html`<div class="mono" style="margin-bottom:10px;color:var(--accent);word-break:break-all">${r.path}</div>
      <div class="folder-list">${r.parent ? html`<button data-p="${r.parent}">${icon('back')}Up one level</button>` : ''}
        ${r.folders.map(f => html`<button data-p="${f.path}">${icon('folder')}${f.name}</button>`)}
        ${r.folders.length ? '' : html`<div style="padding:14px;color:var(--muted)">No folders inside.</div>`}</div>`);
  };
  m.box.querySelector('#fp').addEventListener('click', (e) => { const b = e.target.closest('[data-p]'); if (b) go(b.dataset.p); });
  m.box.querySelector('#fp-ok').addEventListener('click', () => { onPick(current); m.close(); });
  go(start);
}

// ---------------------------------------------------------------- users
async function users(body) {
  const draw = async () => {
    const [list, libs] = await Promise.all([api.get('/api/admin/users'), api.get('/api/admin/libraries')]);
    mount(body, html`
      <div class="actions" style="margin-bottom:22px"><button class="btn primary" id="add-user">${icon('plus')}Add user</button></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>User</th><th>Role</th><th>Libraries</th><th>Last watched</th><th></th></tr></thead><tbody>
      ${list.map(u => html`<tr>
        <td><div style="display:flex;gap:12px;align-items:center"><span class="avatar" style="background:${u.color}">${u.username[0].toUpperCase()}</span><b>${u.username}</b></div></td>
        <td>${u.is_admin ? html`<span class="pill accent">Administrator</span>` : html`<span class="pill">Viewer</span>`}</td>
        <td>${u.is_admin || u.all_libraries ? 'All' : (u.library_ids.map(id => libs.find(l => l.id === id)?.name).filter(Boolean).join(', ') || 'None')}</td>
        <td>${fmtAgo(u.last_watched)}</td>
        <td class="right"><button class="btn small icon" data-edit="${u.id}" aria-label="Edit">${icon('edit')}</button>
          ${u.id !== state.user.id ? html`<button class="btn small icon danger" data-del="${u.id}" aria-label="Remove">${icon('trash')}</button>` : ''}</td></tr>`)}
      </tbody></table></div>`);
    $('#add-user').addEventListener('click', () => userDialog(null, libs, draw));
    body.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => userDialog(list.find(u => u.id === Number(b.dataset.edit)), libs, draw)));
    body.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      const u = list.find(x => x.id === Number(b.dataset.del));
      if (!await confirmDialog(`Remove ${u.username}?`, 'Their account, watch history and My list are deleted.', 'Remove user', true)) return;
      await api.del(`/api/admin/users/${u.id}`); toast(`Removed ${u.username}`); draw();
    }));
  };
  await draw();
}

function userDialog(u, libs, done) {
  const m = modal(html`<h2>${u ? `Edit ${u.username}` : 'Add user'}</h2>
    <form id="uform">
      <div class="field"><label for="uname">Username</label><input class="input" id="uname" value="${u?.username || ''}" required autofocus></div>
      <div class="field"><label for="upass">${u ? 'New password' : 'Password'}</label><input class="input" id="upass" type="password" autocomplete="new-password" ${u ? '' : raw('required minlength="6"')}>
        ${u ? html`<span class="hint">Leave empty to keep the current password.</span>` : ''}</div>
      <div class="field"><label class="check"><input type="checkbox" id="uadmin" ${u?.is_admin ? raw('checked') : ''}>Administrator — can manage libraries, users and settings</label></div>
      <div class="field" id="ulibs"><span class="label">Library access</span>
        <label class="check"><input type="checkbox" id="uall" ${!u || u.all_libraries ? raw('checked') : ''}>All libraries, including ones added later</label>
        <div id="ulist" style="display:grid;gap:8px;margin:6px 0 0 28px">${libs.map(l => html`<label class="check"><input type="checkbox" value="${l.id}" ${u?.library_ids.includes(l.id) ? raw('checked') : ''}>${l.name}</label>`)}</div></div>
      <p class="error-text" id="uerr"></p>
      <div class="foot"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary">${u ? 'Save' : 'Add user'}</button></div>
    </form>`);
  const box = m.box;
  const sync = () => {
    const admin = box.querySelector('#uadmin').checked;
    box.querySelector('#ulibs').hidden = admin;
    box.querySelector('#ulist').hidden = box.querySelector('#uall').checked;
  };
  box.querySelector('#uadmin').addEventListener('change', sync);
  box.querySelector('#uall').addEventListener('change', sync);
  sync();
  box.querySelector('#uform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      username: box.querySelector('#uname').value, password: box.querySelector('#upass').value || null,
      is_admin: box.querySelector('#uadmin').checked, all_libraries: box.querySelector('#uall').checked,
      library_ids: [...box.querySelectorAll('#ulist input:checked')].map(i => Number(i.value)),
    };
    try {
      if (u) await api.put(`/api/admin/users/${u.id}`, payload); else await api.post('/api/admin/users', payload);
      m.close(); toast(u ? 'User saved' : `Added ${payload.username}`); done();
    } catch (ex) { box.querySelector('#uerr').textContent = ex.message; }
  });
}

// ---------------------------------------------------------------- assistants
/** Keys for a program that works LENTA for someone — Jarvis, Vlad's voice assistant (1.26.0).
 *
 * A key is not a sign-in: signing out on a browser does not end it, and it can only do what is ticked
 * here. The server enforces that (assistant.py), so a key without "titles" gets ids and nothing else,
 * whatever the program asks for. The key itself is shown once, when it is made, and never again. */
const SCOPE_TEXT = {
  watch: ['Play and control', 'find titles by name, start them, pause, move them between devices — ids only'],
  titles: ['Titles and details', 'titles, years, descriptions, artwork and photos (data from TMDB: for your own use, never for training)'],
  library: ['Watched and My list', 'mark titles watched and add them to My list'],
  activity: ['Everybody\'s activity', 'read what every user watched, where and for how long, and the assistants\' own usage — reading only (administrator accounts only)'],
  admin: ['Look after LENTA', 'scan libraries, refresh metadata and read the server\'s health (administrator accounts only)'],
};

async function assistants(body) {
  const draw = async () => {
    const [res, users] = await Promise.all([api.get('/api/admin/assistant-keys'), api.get('/api/admin/users')]);
    const who = (id) => users.find(u => u.id === id)?.username || '?';
    mount(body, html`
      <p style="color:var(--muted);margin:0 0 18px;max-width:720px">A key lets a program — a voice assistant, say — use LENTA for one account.
        Signing out does not stop it; removing it here does. It can only do what is ticked.</p>
      <div class="actions" style="margin-bottom:22px"><button class="btn primary" id="add-key">${icon('plus')}Make a key</button></div>
      ${res.keys.length ? html`<div class="table-wrap"><table class="table"><thead><tr><th>Name</th><th>Account</th><th>Can</th><th>Last used</th><th></th></tr></thead><tbody>
      ${res.keys.map(k => html`<tr>
        <td><b>${k.name}</b> <span style="color:var(--faint)">${k.hint}…</span></td>
        <td>${who(k.user_id)}</td>
        <td>${k.scopes.map(s => html`<span class="pill" style="margin:0 4px 4px 0">${SCOPE_TEXT[s]?.[0] || s}</span>`)}</td>
        <td>${k.last_used ? fmtAgo(k.last_used) : 'Never'}</td>
        <td class="right"><button class="btn small icon" data-edit="${k.id}" aria-label="Change">${icon('edit')}</button>
          <button class="btn small icon danger" data-del="${k.id}" aria-label="Remove">${icon('trash')}</button></td></tr>`)}
      </tbody></table></div>` : html`<p style="color:var(--faint)">No keys yet.</p>`}`);
    $('#add-key').addEventListener('click', () => keyDialog(null, users, res, draw));
    body.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => keyDialog(res.keys.find(k => k.id === Number(b.dataset.edit)), users, res, draw)));
    body.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      const k = res.keys.find(x => x.id === Number(b.dataset.del));
      if (!await confirmDialog(`Remove the key "${k.name}"?`, 'The program using it stops working with LENTA at once.', 'Remove key', true)) return;
      await api.del(`/api/admin/assistant-keys/${k.id}`); toast(`Removed ${k.name}`); draw();
    }));
  };
  await draw();
}

function keyDialog(k, users, res, done) {
  const on = new Set(k ? k.scopes : res.default_scopes);
  const m = modal(html`<h2>${k ? `Change ${k.name}` : 'Make a key'}</h2>
    <form id="kform">
      <div class="field"><label for="kname">Name</label><input class="input" id="kname" maxlength="40" value="${k?.name || ''}" placeholder="Jarvis" required autofocus></div>
      ${k ? '' : html`<div class="field"><label for="kuser">For the account</label><select class="input" id="kuser">
        ${users.map(u => html`<option value="${u.id}" ${u.id === state.user.id ? raw('selected') : ''}>${u.username}</option>`)}</select></div>`}
      <div class="field"><span class="label">It can</span>
        ${res.scopes.map(s => html`<label class="check" style="align-items:flex-start"><input type="checkbox" value="${s}" ${on.has(s) ? raw('checked') : ''}>
          <span><b>${SCOPE_TEXT[s]?.[0] || s}</b><br><span class="hint">${SCOPE_TEXT[s]?.[1] || ''}</span></span></label>`)}
        <span class="hint">Never: delete anything, change users, permissions or settings.</span></div>
      <p class="error-text" id="kerr"></p>
      <div class="foot"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary">${k ? 'Save' : 'Make key'}</button></div>
    </form>`);
  const box = m.box;
  box.querySelector('#kform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = box.querySelector('.foot .primary');
    const scopes = [...box.querySelectorAll('.field input[type=checkbox]:checked')].map(i => i.value);
    const name = box.querySelector('#kname').value;
    btn.disabled = true;
    try {
      if (k) {
        await api.patch(`/api/admin/assistant-keys/${k.id}`, { name, scopes });
        m.close(); toast('Key saved'); done(); return;
      }
      const made = await api.post('/api/admin/assistant-keys', { name, scopes, user_id: Number(box.querySelector('#kuser').value) });
      m.close(); done();
      const shown = modal(html`<h2>The key for ${made.name}</h2>
        <p style="color:var(--muted)">Copy it now and give it to the program. LENTA does not keep it and cannot show it again.</p>
        <div class="field"><input class="input" id="kshow" readonly value="${made.key}" style="font-family:monospace"></div>
        <div class="foot"><button type="button" class="btn" id="kcopy">Copy</button><button type="button" class="btn primary" data-close>Done</button></div>`);
      const input = shown.box.querySelector('#kshow');
      input.select();
      shown.box.querySelector('#kcopy').addEventListener('click', async () => {
        try { await navigator.clipboard.writeText(input.value); toast('Copied'); } catch { input.select(); document.execCommand('copy'); toast('Copied'); }
      });
    } catch (ex) { box.querySelector('#kerr').textContent = ex.message; btn.disabled = false; }
  });
}

// ---------------------------------------------------------------- metadata
async function metadata(body, q = new URLSearchParams()) {
  const libId = Number(q.get('library')) || null;
  const lib = libId && state.libraries.find(l => l.id === libId);
  const [items, settings] = await Promise.all([api.get(`/api/admin/unmatched${lib ? `?library_id=${lib.id}` : ''}`), api.get('/api/admin/settings')]);
  mount(body, html`
    ${settings.tmdb_api_key_set ? '' : html`<div class="panel" style="margin-bottom:22px;border-color:var(--accent)"><h3>Online metadata is off</h3>
      <p style="margin:0 0 14px;color:var(--muted)">Posters, descriptions and cast come from The Movie Database. It needs a free key of
        your own — <a href="https://www.themoviedb.org/settings/api" target="_blank" rel="noopener" style="color:var(--accent)">make one here</a>,
        it takes about a minute — then paste it in Settings. Everything else works without it: your files scan, play and keep their place.</p>
      <a class="btn small primary" href="#/settings/metadata-sources">Open settings</a></div>`}
    <h2 class="section-title" style="margin:0 0 6px">Titles without metadata${lib ? ` in ${lib.name}` : ''}</h2>
    ${lib ? html`<p style="margin:0 0 10px"><a href="#/settings/fix-matches" style="color:var(--accent)">Show every library</a></p>` : ''}
    <p style="color:var(--muted);margin:0 0 14px">LENTA tried every reading of these names it could think of — the file name, its folders,
      with and without the year, numbers written both ways, subtitles and editions dropped — and found no confident match.
      Search for the right title to fix them. Audiobooks are looked up on Google Books and Open Library (no key needed).</p>
    ${items.length && (settings.tmdb_api_key_set || items.some(i => i.kind === 'book')) ? html`<div class="actions" style="margin-bottom:18px">
      <button class="btn small" id="retry-all">${icon('refresh')}Search again for all</button><span id="retry-state" class="sub" style="color:var(--muted)"></span></div>` : ''}
    ${items.length ? html`<div class="table-wrap"><table class="table"><thead><tr><th>Title as read from the file</th><th>File</th><th></th></tr></thead><tbody>
      ${items.map(i => html`<tr><td><b>${i.title}</b>${i.year ? ` (${i.year})` : ''}<div class="sub">${{ show: 'TV show', book: 'Audiobook' }[i.kind] || 'Movie'}</div>
        ${i.attempts?.length ? html`<details class="attempts"><summary>Tried ${i.attempts.length} searches</summary><ul>${i.attempts.map(a => html`<li>${a}</li>`)}</ul></details>` : ''}</td>
        <td class="mono" style="word-break:break-all;max-width:420px">${i.path || ''}</td>
        <td class="right"><button class="btn small" data-fix="${i.id}">Fix match</button><button class="btn small icon" data-edit="${i.id}" aria-label="Edit">${icon('edit')}</button></td></tr>`)}
      </tbody></table></div>` : html`<div class="empty" style="padding-top:10px"><h3>Everything is matched</h3><p>Every movie, show and audiobook has metadata.</p></div>`}`);
  $('#retry-all')?.addEventListener('click', async (e) => {
    e.target.disabled = true;
    try {
      let st = await api.post(`/api/admin/unmatched/retry${lib ? `?library_id=${lib.id}` : ''}`);
      while (st.running && body.isConnected) {
        $('#retry-state').textContent = `${st.done} of ${st.total} · ${st.matched} matched`;
        await new Promise(r => setTimeout(r, 1500));
        st = await api.get('/api/admin/unmatched/retry');
      }
      toast(`${st.matched} of ${st.total} titles matched`);
      if (body.isConnected) metadata(body, q);
    } catch (ex) { toast(ex.message, 'error'); e.target.disabled = false; }
  });
  body.querySelectorAll('[data-fix]').forEach(b => b.addEventListener('click', () => {
    const it = items.find(i => i.id === Number(b.dataset.fix));
    matchDialog(it, () => metadata(body, q));
  }));
  body.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => {
    const it = items.find(i => i.id === Number(b.dataset.edit));
    openEditor(it.id, () => metadata(body, q));
  }));
}

// ⋯ next to a library in the menu
export async function libraryMenu(anchor, lib, { move }) {
  let full;
  try { full = (await api.get('/api/admin/libraries')).find(l => l.id === lib.id); } catch (ex) { toast(ex.message, 'error'); return; }
  if (!full) return;
  const video = ['movies', 'shows', 'audiobooks'].includes(full.kind);
  const idx = state.libraries.findIndex(l => l.id === lib.id);
  const busy = full.status.state !== 'idle';
  const items = [{ heading: full.name },
    { label: 'Scan library files', hint: busy ? (full.status.state === 'scanning' ? 'scanning…' : 'waiting…') : '', action: async () => {
      await api.post(`/api/admin/libraries/${lib.id}/scan`); toast(`Scanning ${full.name}. Progress is on the Dashboard.`);
    } }];
  if (video) {
    items.push({ label: 'Refresh all metadata', hint: `${full.count} title${full.count === 1 ? '' : 's'}`, action: async () => {
      await api.post(`/api/admin/libraries/${lib.id}/scan?refresh=1`);
      toast(`Refreshing metadata for ${full.name}. Fields you locked stay as they are.`);
    } });
    items.push({ label: 'Fix missing metadata…', hint: full.unmatched ? `${full.unmatched} missing` : 'none missing',
      action: () => { location.hash = `#/settings/fix-matches?library=${lib.id}`; } });
  }
  items.push({ label: 'Edit library…', action: () => libraryDialog(full, () => { refreshView(); }) });
  items.push({ sep: true },
    { label: 'Move up', disabled: idx <= 0, action: () => move(-1) },
    { label: 'Move down', disabled: idx >= state.libraries.length - 1, action: () => move(1) });
  popMenu(anchor, items);
}

export function adminItemMenu(d) {
  return [
    { label: 'Edit metadata…', action: () => openEditor(d.id) },
    { label: 'Refresh Metadata', action: () => refreshMetadata(d.id) },
    { label: 'Fix match…', action: () => matchDialog(d, refreshView) },
  ];
}

function matchDialog(item, done) {
  const book = item.kind === 'book';
  const series = item.series || item.extra?.series;
  const q0 = book ? [series && !item.title.toLowerCase().includes(series.toLowerCase()) ? `${series}: ${item.title}` : item.title,
    item.artist].filter(Boolean).join(' by ') : item.title;
  const m = modal(html`<h2>Fix match</h2>
    <form id="mform" style="display:flex;gap:8px;margin-bottom:16px">
      <input class="input" id="mq" value="${q0}" aria-label="Title" style="flex:1">
      <input class="input" id="my" value="${item.year || ''}" aria-label="Year" placeholder="Year" style="width:90px">
      <button class="btn primary">${icon('search')}Search</button></form>
    <div class="match-results" id="mres"><p style="color:var(--muted)">${book ? 'Search Google Books and Open Library for the right book. Write "title by author" to narrow it down.'
      : `Search TMDB for the right ${item.kind === 'show' ? 'show' : 'movie'}.`}</p></div>
    <div class="foot"><button class="btn" data-close>Cancel</button></div>`, { wide: true });
  const box = m.box;
  let query = '';
  const run = async () => {
    const res = box.querySelector('#mres');
    mount(res, html`<p style="color:var(--muted)">Searching…</p>`);
    try {
      const yr = box.querySelector('#my').value.trim();
      query = box.querySelector('#mq').value;
      const results = await api.get(isOutnowId(item.id)    // an Out Now title has its own Fix match (1.28.0)
        ? `${adminBase(item.id)}/match?query=${encodeURIComponent(query)}${yr ? `&year=${yr}` : ''}`
        : `/api/admin/match?item_id=${item.id}&query=${encodeURIComponent(query)}${yr ? `&year=${yr}` : ''}`);
      mount(res, results.length ? results.map(r => html`<button class="match-result${book ? ' book' : ''}" ${book ? raw(`data-book="${esc(r.book_id)}" data-source="${esc(r.source)}"`) : raw(`data-tmdb="${esc(r.tmdb_id)}"`)}>
        ${r.poster ? html`<img src="${img(r.poster, 92)}" alt="">` : html`<span class="ph"></span>`}
        <span><b>${r.title}</b>${r.year ? ` (${r.year})` : ''}${r.authors?.length ? html`<div class="sub">${r.authors.join(', ')}${r.source === 'openlibrary' ? ' · Open Library' : ''}</div>` : ''}<p class="clamp-3">${r.overview || ''}</p></span></button>`)
        : html`<p style="color:var(--muted)">No results. ${book ? 'Try the title alone, or the title in the book\'s language.' : 'Try the original title or remove the year.'}</p>`);
    } catch (ex) { mount(res, html`<p class="error-text">${ex.message}</p>`); }
  };
  box.querySelector('#mform').addEventListener('submit', (e) => { e.preventDefault(); run(); });
  box.querySelector('#mres').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-tmdb], [data-book]');
    if (!b) return;
    b.disabled = true;
    try {
      await api.post(`${adminBase(item.id)}/match`, b.dataset.book
        ? { book_id: b.dataset.book, source: b.dataset.source, query } : { tmdb_id: Number(b.dataset.tmdb) });
      m.close(); toast('Match applied'); done();
    } catch (ex) { toast(ex.message, 'error'); b.disabled = false; }
  });
  run();
}

// ---------------------------------------------------------------- HTTP and HTTPS
const CERT_ACCEPT = '.pem,.crt,.cer,.der,.key,.pfx,.p12';

function netDot(st) {
  if (!st) return '';
  const cls = st.state === 'running' ? 'ok' : st.state === 'error' ? 'bad' : 'off';
  const txt = st.state === 'running' ? `on port ${st.port}` : st.state === 'error' ? (st.error || 'not working') : 'off';
  return html`<span class="net-dot ${cls}"></span><span>${txt}</span>`;
}

function certSummary(c) {
  if (!c) return '';
  if (!c.ok && c.error) return html`<div class="net-cert bad">${c.error}</div>`;
  return html`<div class="net-cert${c.expired ? ' bad' : c.days_left < 21 ? ' warn' : ''}">
    <b>${c.subject}</b>${c.self_made ? '' : html` · issued by ${c.issuer}`} · valid until ${c.valid_until}${c.expired ? ' (expired)' : ` (${c.days_left} days)`}
    <div class="sub">For: ${c.names.join(', ')}</div></div>`;
}

function netPanel(n) {
  const st = n.status || {};
  const cert = n.certificate || {};
  const host = location.hostname;
  const links = [];
  if (st.http?.state === 'running') links.push(`http://${host}:${st.http.port}`);
  if (st.https?.state === 'running') links.push(`https://${host}:${st.https.port}`);
  const radio = (v, label, extra = '') => html`<label class="check net-mode"><input type="radio" name="net-mode" value="${v}" ${n.cert_mode === v ? raw('checked') : ''}><span>${label}${extra}</span></label>`;
  return html`<div data-panel="http-and-https" class="panel"><h3>HTTP and HTTPS</h3>
    ${n.managed ? '' : html`<p class="net-warn">This server was started without LENTA's listener manager, so changes here take effect after a restart.</p>`}
    ${st.fallback ? html`<p class="net-warn">LENTA couldn't listen as set below, so it started plain HTTP on port ${st.http?.port} to let you fix it.</p>` : ''}
    <div class="net-row">
      <label class="check"><input type="checkbox" id="n-http" ${n.http_enabled ? raw('checked') : ''}><b>HTTP</b></label>
      <input class="input net-port" id="n-http-port" type="number" min="1024" max="65535" value="${n.http_port}" aria-label="HTTP port">
      <span class="net-state">${netDot(st.http)}</span></div>
    <div class="net-row">
      <label class="check"><input type="checkbox" id="n-https" ${n.https_enabled ? raw('checked') : ''}><b>HTTPS</b></label>
      <input class="input net-port" id="n-https-port" type="number" min="1024" max="65535" value="${n.https_port}" aria-label="HTTPS port">
      <span class="net-state">${netDot(st.https)}</span></div>
    <span class="hint">Both can run at the same time on different ports. Keep at least one on. Ports 1024–65535.</span>
    ${links.length ? html`<div class="net-links">Open LENTA at ${links.map((u, i) => html`${i ? ' · ' : ''}<a href="${u}">${u}</a>`)}</div>` : ''}

    <div class="net-certs" id="n-cert-box">
      <div class="art-col-head" style="margin:16px 0 6px">HTTPS certificate</div>
      ${radio('auto', html`<b>Made by LENTA</b><small>Works at once. Browsers warn about it until you install LENTA's certificate on the device (once).</small>`)}
      <div class="net-sub" data-for="auto">
        ${cert.mode === 'auto' ? certSummary(cert) : ''}
        <div class="field" style="margin:10px 0"><label for="n-names">Other names or addresses <span style="color:var(--muted);font-weight:400">(optional)</span></label>
          <input class="input" id="n-names" value="${n.cert_names}" placeholder="e.g. lenta.home, 203.0.113.7">
          <span class="hint">This server's names and IP addresses (${n.addresses.join(', ') || 'local'}) are included by themselves.</span></div>
        <div class="actions"><a class="btn small" href="/api/https/lenta-ca.crt" download="lenta-ca.crt">${icon('download')}Download LENTA's certificate</a>
          <button type="button" class="btn small" id="n-regen">${icon('refresh')}Make a new one</button></div>
        <span class="hint">Open the downloaded file on each phone, tablet or computer and install it as a trusted certificate (see the guide), and the browser warning is gone for good.</span>
      </div>
      ${radio('upload', html`<b>My own certificate — upload it</b><small>From Let's Encrypt, your company or a certificate seller: PEM, CRT + KEY, or a PFX/P12 file.</small>`)}
      <div class="net-sub" data-for="upload">
        ${cert.own ? html`<div class="sub" style="margin-bottom:6px">Uploaded:</div>${certSummary({ ...cert.own, ok: true })}` : ''}
        <div class="net-upload">
          <input type="file" id="n-files" accept="${CERT_ACCEPT}" multiple>
          <input class="input" id="n-pass" type="password" autocomplete="new-password" placeholder="Password (only if the file has one)">
          <button type="button" class="btn small" id="n-upload">Upload</button></div>
        <span class="hint">Choose the certificate and its private key together (or one .pfx/.p12). Include the chain (fullchain) if you have it.</span>
        <div class="sub" id="n-upload-result"></div>
      </div>
      ${radio('path', html`<b>My own certificate — files on this server</b><small>For certificates renewed on the server, e.g. by certbot. LENTA notices renewals by itself.</small>`)}
      <div class="net-sub" data-for="path">
        ${cert.mode === 'path' ? certSummary(cert) : ''}
        <div class="field" style="margin:10px 0 6px"><label for="n-crt">Certificate file</label>
          <input class="input mono" id="n-crt" value="${n.cert_path_crt}" placeholder="/etc/letsencrypt/live/example.com/fullchain.pem"></div>
        <div class="field" style="margin:0 0 6px"><label for="n-key">Private key file</label>
          <input class="input mono" id="n-key" value="${n.cert_path_key}" placeholder="/etc/letsencrypt/live/example.com/privkey.pem"></div>
        <span class="hint">LENTA's service account must be able to read both files (see the guide).</span>
      </div>
      ${cert.mode !== 'auto' && !cert.ok && cert.error ? html`<p class="net-warn">${cert.error}</p>` : ''}
    </div>
    <span class="hint" style="display:block;margin-top:12px">Changes take effect a moment after <b>Save</b>, without restarting LENTA.
      If this server has a firewall, open a new port there too (e.g. <code>sudo ufw allow 8443/tcp</code>).</span>
  </div>`;
}

function netPayload(body) {
  const q = (id) => body.querySelector(id);
  return {
    http_enabled: q('#n-http').checked, http_port: Number(q('#n-http-port').value),
    https_enabled: q('#n-https').checked, https_port: Number(q('#n-https-port').value),
    cert_mode: body.querySelector('[name="net-mode"]:checked')?.value || 'auto',
    cert_names: q('#n-names').value.trim(),
    cert_path_crt: q('#n-crt').value.trim(), cert_path_key: q('#n-key').value.trim(),
  };
}

function netWire(body, n) {
  const q = (id) => body.querySelector(id);
  const showMode = () => {
    const m = body.querySelector('[name="net-mode"]:checked')?.value || 'auto';
    body.querySelectorAll('.net-sub').forEach(d => { d.hidden = d.dataset.for !== m; });
    q('#n-cert-box').classList.toggle('dim', !q('#n-https').checked);
  };
  body.querySelectorAll('[name="net-mode"]').forEach(r => r.addEventListener('change', showMode));
  // keep at least one on: unticking the last one ticks it back
  [['#n-http', '#n-https'], ['#n-https', '#n-http']].forEach(([a, b]) => q(a).addEventListener('change', () => {
    if (!q(a).checked && !q(b).checked) { q(a).checked = true; toast('Keep HTTP or HTTPS on, or nobody could reach LENTA', 'error'); }
    showMode();
  }));
  showMode();
  q('#n-regen').addEventListener('click', async (e) => {
    const b = e.currentTarget; b.disabled = true;
    try { await api.post('/api/admin/network/regenerate'); toast('New certificate made'); await new Promise(r => setTimeout(r, 1500)); settings(body); }
    catch (ex) { toast(ex.message, 'error'); b.disabled = false; }
  });
  q('#n-upload').addEventListener('click', async (e) => {
    const b = e.currentTarget, out = q('#n-upload-result'), files = [...q('#n-files').files];
    if (!files.length) return toast('Choose your certificate and key files first', 'error');
    b.disabled = true; out.textContent = 'Checking…'; out.style.color = '';
    try {
      const enc = await Promise.all(files.map(f => f.arrayBuffer().then(buf => {
        let bin = ''; const bytes = new Uint8Array(buf);
        for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
        return btoa(bin);
      })));
      const r = await api.post('/api/admin/network/certificate', { files: enc, password: q('#n-pass').value });
      const c = r.certificate;
      out.textContent = `Accepted: ${c.subject}, valid until ${c.valid_until}. Press Save to use it.`;
      body.querySelector('[name="net-mode"][value="upload"]').checked = true;
      q('#n-files').value = ''; q('#n-pass').value = '';
      toast('Certificate checked and stored');
    } catch (ex) { out.textContent = ex.message; out.style.color = 'var(--red)'; }
    finally { b.disabled = false; }
  });
}

/** After saving: if the address this page came from no longer works, show the new one. */
function netMoved(n, w) {
  const scheme = location.protocol.replace(':', '');
  const port = Number(location.port) || (scheme === 'https' ? 443 : 80);
  if (n.this && n.this.port && n.this.port !== port) return false;     // behind a proxy: its address doesn't change
  const still = scheme === 'https' ? (w.https_enabled && w.https_port === port) : (w.http_enabled && w.http_port === port);
  if (still) return false;
  const same = scheme === 'https' ? (w.https_enabled && w.https_port) : (w.http_enabled && w.http_port);
  const target = same ? `${scheme}://${location.hostname}:${same}`
    : w.https_enabled ? `https://${location.hostname}:${w.https_port}` : `http://${location.hostname}:${w.http_port}`;
  const url = `${target}/#/settings/network`;
  modal(html`<h2>LENTA moved</h2>
    <p>Saved. In a moment this address stops working and LENTA answers at:</p>
    <p style="font-size:18px;margin:14px 0"><b>${target}</b></p>
    ${target.startsWith('https') ? html`<p style="color:var(--muted);font-size:14px">With LENTA's own certificate the browser warns the first time (until you install it): choose to continue to the site.</p>` : ''}
    ${target.split(':')[0] !== scheme ? html`<p style="color:var(--muted);font-size:14px">You'll sign in once there: HTTP and HTTPS each keep their own sign-in.</p>` : ''}
    <div class="actions" style="margin-top:18px"><a class="btn primary" href="${url}">Go there</a><button type="button" class="btn" data-close>Stay here</button></div>`);
  return true;
}

// ---------------------------------------------------------------- settings
async function settings(body, page = 'general') {
  // All four at once, not one after another: none of them needs an answer from the one before, and in
  // series the page could not appear until the slowest of four round trips had finished after the other
  // three. (Settings › General and Network both wait for this.)
  const [s, o, art, net] = await Promise.all([
    api.get('/api/admin/settings'),
    api.get('/api/admin/overview?light=1'),     // only the encoder and IMDb are read below
    api.get('/api/admin/artwork-sources'),
    api.get('/api/admin/network').catch(() => null),
  ]);
  const artOrder = { movie: art.movie, show: art.show };
  const hw = o.hardware;
  mount(body, html`<div class="lay-head">${layoutButtons()}</div>${layoutBar()}<form id="sform"><div class="panels" id="aset-panels">
    <div data-panel="general" class="panel"><h3>General</h3>
      <div class="field"><label for="s-name">Server name</label><input class="input" id="s-name" value="${s.server_name}" maxlength="40"></div>
      <div class="field"><label for="s-theme">Default theme</label>
        <select class="input" id="s-theme">${THEMES.map(t => html`<option value="${t.id}" ${t.id === s.default_theme ? raw('selected') : ''}>${t.name} — ${t.desc}</option>`)}</select>
        <span class="hint">Used on the sign-in screen and for users who haven't picked one in their Settings.</span></div>
      <label class="check"><input type="checkbox" id="s-users" ${s.show_users_on_login === '1' ? raw('checked') : ''}>Show profile pictures on the sign-in screen</label>
    </div>

    <div data-panel="scanning" class="panel"><h3>Scanning</h3>
      <div class="field"><label for="s-scan">Scan libraries every</label>
        <select class="input" id="s-scan">${[[0, 'Never — only when I press Scan'], [15, '15 minutes'], [60, 'Hour'], [360, '6 hours'], [1440, 'Day']].map(([v, l]) =>
          html`<option value="${v}" ${String(v) === s.scan_interval_minutes ? raw('selected') : ''}>${l}</option>`)}</select></div>
      <label class="check"><input type="checkbox" id="s-watch" ${s.watch_libraries !== '0' ? raw('checked') : ''}>Watch library folders for new media</label>
      <div class="field" style="margin:8px 0 0 28px"><label for="s-watch-int">Look for new media every</label>
        <select class="input" id="s-watch-int" style="width:180px">${[[30, '30 seconds'], [60, 'minute'], [120, '2 minutes'], [300, '5 minutes']].map(([v, l]) =>
          html`<option value="${v}" ${String(v) === (s.watch_interval || '60') ? raw('selected') : ''}>${l}</option>`)}</select>
        <span class="hint">A film or episode copied into a library folder (also on a NAS) is added with its poster and details shortly after the copy finishes.
          Only folder times are read, so this is light even for big libraries.</span></div>
    </div>

    ${net ? netPanel(net) : ''}

    <div data-panel="online-subtitles" class="panel"><h3>Online subtitles</h3>
      <p style="color:var(--muted);font-size:14px;margin:-6px 0 16px">From OpenSubtitles.com. Create a free account, then an API consumer at opensubtitles.com › API to get a key.
        The login is optional but raises the daily download limit.</p>
      <div class="field"><label for="s-os-key">OpenSubtitles API key</label>
        <input class="input mono" id="s-os-key" autocomplete="off" placeholder="${s.opensubtitles_api_key_set ? `Saved (${s.opensubtitles_api_key_hint}) — paste a new one to replace it` : 'Paste your API key'}"></div>
      <div style="display:flex;gap:12px;flex-wrap:wrap">
        <div class="field" style="flex:1;min-width:150px"><label for="s-os-user">Username (not email)</label><input class="input" id="s-os-user" autocomplete="off" value="${s.opensubtitles_username}">
          <span class="hint" id="s-os-user-hint"></span></div>
        <div class="field" style="flex:1;min-width:150px"><label for="s-os-pass">Password</label>
          <input class="input" id="s-os-pass" type="password" autocomplete="new-password" placeholder="${s.opensubtitles_password_set ? 'Saved — type to replace' : ''}"></div></div>
      <button type="button" class="btn small" id="s-os-test">Test OpenSubtitles</button>
    </div>

    <div data-panel="theme-music" class="panel"><h3>Theme music</h3>
      <label class="check"><input type="checkbox" id="s-music" ${s.theme_music_online === '1' ? raw('checked') : ''}>Look up soundtrack previews online</label>
      <p style="color:var(--muted);font-size:14px;margin:10px 0 0">A theme file next to the media always wins (theme.mp3, theme.flac … or a theme-music folder).
        Without one, LENTA finds the soundtrack album on Apple Music and plays the 30-second preview of its main theme.
        Each person turns theme music on or off in their own Settings.</p>
    </div>

    <div data-panel="metadata" class="panel"><h3>Metadata</h3>
      <div class="field"><label for="s-tmdb">TMDB API key or read access token</label>
        <input class="input mono" id="s-tmdb" placeholder="${s.tmdb_api_key_set ? `Saved (${s.tmdb_api_key_hint}) — paste a new one to replace it` : 'Paste your key'}" autocomplete="off">
        <span class="hint">Free: <a href="https://www.themoviedb.org/settings/api" target="_blank" rel="noopener">make one here</a> —
          takes a minute. Used for posters, descriptions, cast and episode titles. A key belongs to the person who made it,
          so LENTA cannot ship one. In a container you can set it as <span class="mono">LENTA_TMDB_KEY</span> instead.</span></div>
      <div style="display:flex;gap:12px">
        <div class="field" style="flex:1"><label for="s-lang">Language</label><input class="input" id="s-lang" value="${s.metadata_language}" placeholder="en-US">
          <span class="hint">For example en-US or bg-BG</span></div>
        <div class="field" style="width:120px"><label for="s-region">Region</label><input class="input" id="s-region" value="${s.metadata_region}" placeholder="US">
          <span class="hint">For age ratings</span></div></div>
      <button type="button" class="btn small" id="s-test">Test key</button>
    </div>

    <div data-panel="artwork-sources" class="panel wide"><h3>Artwork sources</h3>
      <p style="color:var(--muted);font-size:14px;margin:-6px 0 16px">Where posters, backgrounds and logos come from. For each picture the
        first switched-on source that has one is used; the editor's Poster, Background and Logo tabs offer the pictures of every
        switched-on source. Pictures you choose or upload yourself are locked and never replaced.</p>
      <div class="art-cols">${['movie', 'show'].map(k => html`<div><div class="art-col-head">${k === 'movie' ? 'Movies' : 'TV shows'}</div>
        <ol class="art-sources" data-kind="${k}"></ol></div>`)}</div>
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-top:18px">
        <div class="field" style="flex:1;min-width:230px;margin:0"><label for="s-fanart">Fanart.tv project API key</label>
          <input class="input mono" id="s-fanart" autocomplete="off" placeholder="${s.fanart_api_key_set ? `Saved (${s.fanart_api_key_hint}) — paste a new one to replace it` : 'Paste the project key'}"></div>
        <div class="field" style="flex:1;min-width:230px;margin:0"><label for="s-fanart-client">Personal API key <span style="color:var(--muted);font-weight:400">(optional)</span></label>
          <input class="input mono" id="s-fanart-client" autocomplete="off" placeholder="${s.fanart_client_key_set ? `Saved (${s.fanart_client_key_hint})` : 'Paste the personal key'}"></div>
        <button type="button" class="btn small" id="s-fanart-test">Test Fanart.tv</button>
        <button type="button" class="btn small" id="s-art-apply">${icon('refresh')}Apply to every title now</button></div>
      <span class="hint" style="display:block;margin-top:8px">Fanart.tv is free: sign up at fanart.tv and open <b>Get an API key</b>. The <b>project key</b> is
        required; the personal key is optional and makes newly added pictures show up sooner.
        <b>Apply to every title now</b> saves this order and picks each title's pictures again in the background; new titles follow it automatically.</span>
      <div class="sub" id="s-art-state" style="margin-top:8px;color:var(--muted)"></div>
    </div>

    <div data-panel="trailers" class="panel"><h3>Trailers</h3>
      <p style="color:var(--muted);font-size:14px;margin:-6px 0 14px">Each title's trailer comes from the first of these that has one:</p>
      <ol class="tr-order">
        <li><b>Your trailer files</b> — next to the movie: <code>Movie Name-trailer.mp4</code>, <code>trailer.mp4</code>, or any video in a
          <code>trailers</code> folder (like Plex and Jellyfin). MP4, M4V, WebM or MOV.</li>
        <li><label class="check" style="margin:0"><input type="checkbox" id="s-apple" ${s.apple_trailers !== '0' ? raw('checked') : ''}>
          <span><b>Apple TV trailers</b> — HD video from Apple for movies, no key needed</span></label></li>
        <li><label class="check" style="margin:0"><input type="checkbox" id="s-kc" ${s.kinocheck_trailers !== '0' ? raw('checked') : ''}>
          <span><b>KinoCheck</b> — official trailers chosen by an editorial team, 1080p or better, in English (German too when your metadata language is German). Played from YouTube.</span></label>
          <div class="kc-key">
            <div class="field"><label for="s-kc-key">KinoCheck API key <span style="color:var(--muted);font-weight:400">(optional: without one, 1,000 lookups a day)</span></label>
              <input class="input mono" id="s-kc-key" autocomplete="off" placeholder="${s.kinocheck_api_key_set ? `Saved (${s.kinocheck_api_key_hint}) — paste a new one to replace it` : 'Paste your KinoCheck API key'}"></div>
            <button type="button" class="btn small" id="s-kc-test">Test KinoCheck</button>
          </div>
          <div class="sub" id="s-kc-result" style="margin:6px 0 0 26px;font-size:13px;color:var(--muted)"></div></li>
        <li><b>YouTube</b> — the other trailers listed on TMDB</li>
      </ol>
      <p style="color:var(--muted);font-size:13px;margin:10px 0 0">Your files and Apple's play directly in LENTA: no ads, no YouTube logo, and they start at once. KinoCheck picks the official trailer in the best quality, so you get fewer fan-made or low-quality uploads.
        Pick a different one per title in Edit metadata › Trailers.</p>
      <div class="actions" style="margin-top:12px"><button type="button" class="btn small" id="s-apple-test">Test Apple trailers</button></div>
      <div class="sub" id="s-apple-result" style="margin-top:8px;font-size:13px;color:var(--muted)"></div>
    </div>

    <div data-panel="seek-bar-previews" class="panel"><h3>Seek-bar previews</h3>
      <p style="color:var(--muted);font-size:14px;margin:-6px 0 14px">Pictures from the video above the player's time bar while you move along it (like Plex).
        LENTA makes them in the background at low priority: a minute or two per film, a few MB each, stored in the data folder.</p>
      <label class="check"><input type="checkbox" id="s-trick" ${s.trickplay !== '0' ? raw('checked') : ''}>Make seek-bar preview pictures</label>
      <div class="field" style="margin-top:12px"><label for="s-trick-int">One picture every</label>
        <select class="input" id="s-trick-int" style="width:160px">${[5, 10, 15, 20, 30].map(n => html`<option value="${n}" ${String(n) === (s.trickplay_interval || '10') ? raw('selected') : ''}>${n} seconds</option>`)}</select>
        <span class="hint">Changing this makes all pictures again.</span></div>
    </div>

    <div data-panel="intro-detection" class="panel"><h3>Intro detection</h3>
      <p style="color:var(--muted);font-size:14px;margin:-6px 0 14px">Finds the intro of every TV episode by comparing the sound of the episodes of a season
        (the same theme tune, 15 seconds to 2½ minutes long), so the player can offer <b>Skip intro</b>. Runs in the background at low priority and reads only
        the first minutes of each episode. Each person chooses in their Settings whether to see a button, skip automatically, or neither.</p>
      <label class="check"><input type="checkbox" id="s-intro" ${s.intro_detection !== '0' ? raw('checked') : ''}>Detect intros in TV shows</label>
    </div>

    <div data-panel="about-panel-extras" class="panel"><h3>About panel extras</h3>
      <p style="color:var(--muted);font-size:14px;margin:-6px 0 16px">Fill each title's About panel with more than TMDB has.</p>
      <label class="check"><input type="checkbox" id="s-imdb" ${s.imdb_ratings !== '0' ? raw('checked') : ''}>Show IMDb ratings</label>
      <p style="color:var(--muted);font-size:13px;margin:4px 0 16px 30px">No key needed: from IMDb's free daily ratings file (for personal, non-commercial use),
        refreshed once a day.${o.imdb?.rated ? ` ${o.imdb.rated} titles rated${o.imdb.updated ? `, updated ${fmtAgo(o.imdb.updated)}` : ''}.` : ''}${o.imdb?.error ? ` Last update failed: ${o.imdb.error}` : ''}</p>
      <label class="check"><input type="checkbox" id="s-wiki" ${s.wikipedia_summaries !== '0' ? raw('checked') : ''}>Show the Wikipedia summary</label>
      <p style="color:var(--muted);font-size:13px;margin:4px 0 16px 30px">No key needed. In your metadata language when that Wikipedia has the article, otherwise in English.</p>
      <div class="field"><label for="s-omdb">OMDb API key <span style="color:var(--muted);font-weight:400">(optional)</span></label>
        <input class="input mono" id="s-omdb" autocomplete="off" placeholder="${s.omdb_api_key_set ? `Saved (${s.omdb_api_key_hint}) — paste a new one to replace it` : 'Paste your key'}">
        <span class="hint">Adds IMDb rating and votes, Rotten Tomatoes, Metacritic, awards and box office. Free key (1,000 lookups a day) at omdbapi.com → API Key; click the activation link they e-mail you.</span></div>
      <button type="button" class="btn small" id="s-omdb-test">Test OMDb</button>
    </div>

    <div data-panel="transcoding" class="panel"><h3>Transcoding</h3>
      <div class="field"><label for="s-hw">Hardware acceleration</label>
        <select class="input" id="s-hw">${[['auto', 'Automatic (best available)'], ['nvenc', 'NVIDIA NVENC'], ['qsv', 'Intel Quick Sync'], ['vaapi', 'VA-API (Intel / AMD)'], ['none', 'Off — CPU only']].map(([v, l]) =>
          html`<option value="${v}" ${v === s.hw_accel ? raw('selected') : ''}>${l}${hw.available.includes(v) ? ' ✓' : ''}</option>`)}</select>
        <span class="hint">Now using ${hw.encoder}. Working on this machine: ${hw.available.join(', ') || 'no hardware encoder'}.</span></div>
      <div class="field"><label for="s-dev">VA-API device</label><input class="input mono" id="s-dev" value="${s.vaapi_device}"></div>
      <div class="field"><label for="s-preset">CPU encoder speed</label><select class="input" id="s-preset">${['ultrafast', 'superfast', 'veryfast', 'faster', 'fast', 'medium'].map(p =>
        html`<option ${p === s.x264_preset ? raw('selected') : ''}>${p}</option>`)}</select><span class="hint">Faster uses less CPU and gives slightly larger streams.</span></div>
      <div class="field"><label for="s-max">Simultaneous conversions</label><input class="input" id="s-max" type="number" min="1" max="16" value="${s.max_transcodes}" style="width:120px"></div>
      <button type="button" class="btn small" id="s-detect">${icon('refresh')}Detect hardware again</button>
    </div>
    </div>
    <div id="aset-hidden" hidden></div>
  </form>`);
  // only this page's blocks are shown and arranged; the others stay in the form (hidden) so Save keeps their values
  const keep = SETTINGS_PAGES[page] || ['general'];
  const stash = body.querySelector('#aset-hidden');
  [...body.querySelectorAll('#aset-panels > .panel')].forEach(p => { if (!keep.includes(p.dataset.panel)) stash.append(p); });
  // one Save (top and bottom right) for the settings on this page; Discard puts them back
  const form = { dirty: () => false, save: () => saveForm(), discard: () => settings(body, page) };
  const lay = blockLayout({ root: body, canvas: body.querySelector('#aset-panels'), ...layoutPref('admin_settings_layout', page), form });
  const val = (id) => body.querySelector(id).value;
  const netInitial = net ? netPayload(body) : null;
  if (net) netWire(body, net);
  const payload = () => ({
    server_name: val('#s-name'), scan_interval_minutes: val('#s-scan'), watch_libraries: body.querySelector('#s-watch').checked ? '1' : '0', watch_interval: val('#s-watch-int'),
    show_users_on_login: body.querySelector('#s-users').checked ? '1' : '0',
    default_theme: val('#s-theme'), theme_music_online: body.querySelector('#s-music').checked ? '1' : '0',
    opensubtitles_api_key: val('#s-os-key').trim() || null, opensubtitles_username: val('#s-os-user').trim(),
    opensubtitles_password: val('#s-os-pass') || null,
    tmdb_api_key: val('#s-tmdb').trim() || null, metadata_language: val('#s-lang'), metadata_region: val('#s-region'),
    wikipedia_summaries: body.querySelector('#s-wiki').checked ? '1' : '0',
    imdb_ratings: body.querySelector('#s-imdb').checked ? '1' : '0',
    apple_trailers: body.querySelector('#s-apple').checked ? '1' : '0',
    kinocheck_trailers: body.querySelector('#s-kc').checked ? '1' : '0',
    trickplay: body.querySelector('#s-trick').checked ? '1' : '0', trickplay_interval: val('#s-trick-int'),
    intro_detection: body.querySelector('#s-intro').checked ? '1' : '0',
    kinocheck_api_key: val('#s-kc-key').trim() || null,
    fanart_api_key: val('#s-fanart').trim() || null, fanart_client_key: val('#s-fanart-client').trim() || null,
    artwork_sources_movie: artOrder.movie.map(x => ({ id: x.id, enabled: x.enabled })),
    artwork_sources_show: artOrder.show.map(x => ({ id: x.id, enabled: x.enabled })), omdb_api_key: val('#s-omdb').trim() || null,
    hw_accel: val('#s-hw'), vaapi_device: val('#s-dev'), x264_preset: val('#s-preset'), max_transcodes: val('#s-max'),
  });
  const snap = () => JSON.stringify([payload(), net ? netPayload(body) : null]);
  let initial = null;
  setTimeout(() => {                                    // after the page has filled in its controls
    if (!body.isConnected) return;
    initial = snap();
    form.dirty = () => initial !== null && snap() !== initial;
    const changed = () => lay.changed();
    body.querySelector('#sform').addEventListener('input', changed);
    body.querySelector('#sform').addEventListener('change', changed);
    body.querySelector('#sform').addEventListener('click', () => setTimeout(changed, 0));
    changed();
  }, 0);
  body.querySelector('#sform').addEventListener('submit', (e) => { e.preventDefault(); saveForm(); });
  async function saveForm() {
    try {
      const p = payload();
      const keyAdded = p.tmdb_api_key && !s.tmdb_api_key_set;
      const n = net ? netPayload(body) : null;
      const netChanged = n && JSON.stringify(n) !== JSON.stringify(netInitial);
      if (netChanged) await api.put('/api/admin/network', n);       // checked first: a refusal saves nothing
      await api.put('/api/admin/settings', p);
      state.user.server_name = p.server_name;
      state.server = { ...(state.server || {}), theme: p.default_theme };
      renderRail();
      toast('Settings saved');
      api.get('/api/me/prefs').then(r => { state.features = r.features; }).catch(() => {});
      if (keyAdded) {
        await api.post('/api/admin/scan');
        toast('Fetching metadata for your libraries');
      }
      if (netChanged && netMoved(net, n)) return;                 // this page's address is gone: say where to go
      if (netChanged) { toast('HTTP and HTTPS are being updated'); await new Promise(r => setTimeout(r, 1800)); }
      settings(body, page);
    } catch (ex) { toast(ex.message, 'error'); }
  }
  const osUser = body.querySelector('#s-os-user');
  const osHint = () => {
    const isEmail = osUser.value.includes('@');
    body.querySelector('#s-os-user-hint').textContent = isEmail
      ? 'This looks like an email. OpenSubtitles only accepts the username shown on your profile.' : '';
    body.querySelector('#s-os-user-hint').style.color = isEmail ? 'var(--red)' : '';
  };
  osUser.addEventListener('input', osHint);
  osHint();
  body.querySelector('#s-os-test').addEventListener('click', async () => {
    try {
      await api.put('/api/admin/settings', { opensubtitles_api_key: val('#s-os-key').trim() || null,
        opensubtitles_username: val('#s-os-user').trim(), opensubtitles_password: val('#s-os-pass') || null });
      const r = await api.post('/api/admin/settings/test-opensubtitles');
      toast(r.user ? `OpenSubtitles works — signed in as ${r.user}${r.remaining != null ? `, ${r.remaining} downloads left today` : ''}` : 'OpenSubtitles key works (no login)');
    } catch (ex) { toast(ex.message, 'error'); }
  });
  body.querySelector('#s-test').addEventListener('click', async () => {
    try { await api.post('/api/admin/settings/test-tmdb', { tmdb_api_key: val('#s-tmdb').trim() || null }); toast('TMDB key works'); }
    catch (ex) { toast(ex.message, 'error'); }
  });
  // ---- artwork sources: tick to use, arrows to reorder (saved with Save)
  const drawSources = () => body.querySelectorAll('.art-sources').forEach(ol => {
    const k = ol.dataset.kind, list = artOrder[k];
    mount(ol, list.map((x, i) => html`<li class="${x.enabled ? '' : 'off'}">
      <label class="check"><input type="checkbox" data-src="${i}" ${x.enabled ? raw('checked') : ''}>
        <span><b>${x.name}</b><small>${x.hint}</small></span></label>
      <span class="art-move"><button type="button" class="btn small icon" data-up="${i}" ${i === 0 ? raw('disabled') : ''} aria-label="Move ${x.name} up">${icon('chevron')}</button>
        <button type="button" class="btn small icon down" data-down="${i}" ${i === list.length - 1 ? raw('disabled') : ''} aria-label="Move ${x.name} down">${icon('chevron')}</button></span></li>`));
    ol.querySelectorAll('[data-src]').forEach(cb => cb.addEventListener('change', () => { list[Number(cb.dataset.src)].enabled = cb.checked; drawSources(); }));
    const move = (i, d) => { const j = i + d; [list[i], list[j]] = [list[j], list[i]]; drawSources(); };
    ol.querySelectorAll('[data-up]').forEach(b => b.addEventListener('click', () => move(Number(b.dataset.up), -1)));
    ol.querySelectorAll('[data-down]').forEach(b => b.addEventListener('click', () => move(Number(b.dataset.down), 1)));
  });
  drawSources();
  body.querySelector('#s-kc-test').addEventListener('click', async (e) => {
    const btn = e.currentTarget, out = body.querySelector('#s-kc-result');
    btn.disabled = true; out.textContent = 'Asking KinoCheck…'; out.style.color = '';
    try {
      const r = await api.post('/api/admin/settings/test-kinocheck', { kinocheck_api_key: val('#s-kc-key').trim() || null });
      out.textContent = r.message; out.style.color = r.ok ? '' : 'var(--red)';
      if (r.report?.length) {
        const d = document.createElement('details'), sm = document.createElement('summary'), pre = document.createElement('pre');
        sm.textContent = 'What KinoCheck answered'; pre.textContent = r.report.join('\n');
        pre.style.cssText = 'white-space:pre-wrap;word-break:break-all;font-size:12px;margin:6px 0 0;color:var(--muted)';
        d.append(sm, pre); d.style.marginTop = '6px'; out.append(d);
      }
    } catch (ex) { out.textContent = ex.message; out.style.color = 'var(--red)'; }
    finally { btn.disabled = false; }
  });
  body.querySelector('#s-apple-test').addEventListener('click', async (e) => {
    const btn = e.currentTarget, out = body.querySelector('#s-apple-result');
    btn.disabled = true; out.textContent = 'Asking Apple…';
    try {
      const r = await api.post('/api/admin/settings/test-apple', {});
      out.textContent = r.message + ' ';
      out.style.color = r.ok ? '' : 'var(--red)';
      if (r.report?.length) {
        const d = document.createElement('details'), sm = document.createElement('summary'), pre = document.createElement('pre');
        sm.textContent = 'What Apple answered'; pre.textContent = r.report.join('\n');
        pre.style.cssText = 'white-space:pre-wrap;font-size:12px;margin:6px 0 0;color:var(--muted)';
        d.append(sm, pre); d.style.marginTop = '6px'; out.append(d);
      }
      if (r.sample) { const a = document.createElement('a'); a.href = r.sample; a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'Play the sample'; out.append(a); }
    } catch (ex) { out.textContent = ex.message; out.style.color = 'var(--red)'; }
    finally { btn.disabled = false; }
  });
  body.querySelector('#s-fanart-test').addEventListener('click', async () => {
    try { const r = await api.post('/api/admin/settings/test-fanart', { fanart_api_key: val('#s-fanart').trim() || null, fanart_client_key: val('#s-fanart-client').trim() || null }); toast(`Fanart.tv key works — ${r.sample}`); }
    catch (ex) { toast(ex.message, 'error'); }
  });
  const artState = (st) => {
    const el = body.querySelector('#s-art-state');
    if (!el) return;
    el.textContent = st.running ? `Picking pictures: ${st.done} of ${st.total} titles · ${st.changed} changed so far`
      : st.finished ? `Last run: ${st.changed} of ${st.total} titles got new pictures` : '';
  };
  artState(art.apply);
  body.querySelector('#s-art-apply').addEventListener('click', async (e) => {
    e.currentTarget.disabled = true;
    try {
      await api.put('/api/admin/settings', payload());
      let st = await api.post('/api/admin/artwork/apply');
      toast('Saved. Picking pictures for every title in the background.');
      while (st.running && body.isConnected) { artState(st); await new Promise(r => setTimeout(r, 2000)); st = (await api.get('/api/admin/artwork-sources')).apply; }
      artState(st);
    } catch (ex) { toast(ex.message, 'error'); }
    if (body.isConnected) body.querySelector('#s-art-apply').disabled = false;
  });
  body.querySelector('#s-omdb-test').addEventListener('click', async () => {
    try {
      const r = await api.post('/api/admin/settings/test-omdb', { omdb_api_key: val('#s-omdb').trim() || null });
      toast(`OMDb key works — ${r.sample}`);
    } catch (ex) { toast(ex.message, 'error'); }
  });
  body.querySelector('#s-detect').addEventListener('click', async (e) => {
    e.currentTarget.disabled = true;
    const r = await api.post('/api/admin/hardware/detect');
    toast(`Using ${r.encoder}${r.available.length ? ` · found ${r.available.join(', ')}` : ''}`);
    settings(body);
  });
}

// ---------------------------------------------------------------- logs
async function logs(body) {
  const draw = async () => {
    const rows = await api.get('/api/admin/logs?limit=300');
    if (!body.isConnected) { clearInterval(pollTimer); return; }
    mount(body, html`<div class="table-wrap"><table class="table"><thead><tr><th>Time</th><th>Level</th><th>Source</th><th>Message</th></tr></thead><tbody>
      ${rows.map(r => html`<tr class="log-row ${r.level}"><td style="white-space:nowrap">${new Date(r.time * 1000).toLocaleTimeString()}</td><td>${r.level}</td><td>${r.source}</td>
        <td style="word-break:break-word">${r.message}</td></tr>`)}</tbody></table></div>
      ${rows.length ? '' : html`<p style="color:var(--muted)">Nothing logged yet.</p>`}`);
  };
  await draw();
  pollTimer = setInterval(draw, 5000);
}
