// Online subtitle search (OpenSubtitles through the server) and the subtitle dialog on media pages.
import { api } from './api.js';
import { state } from './app.js';
import { confirmDialog, html, icon, lang as langFallback, modal, mount, raw, toast } from './ui.js';

export async function ensureLanguages() {
  if (!state.languages?.length) {
    try { state.languages = await api.get('/api/languages'); } catch { state.languages = []; }
  }
  return state.languages;
}

export function langName(code) {
  const c = (code || '').toLowerCase();
  const hit = (state.languages || []).find(l => l.code === c) || (state.languages || []).find(l => l.code === c.split('-')[0]);
  return hit ? hit.native : langFallback(code);
}

export function languageOptions(selected, { any = null } = {}) {
  return html`${any ? html`<option value="">${any}</option>` : ''}${(state.languages || []).map(l =>
    html`<option value="${l.code}" ${l.code === selected ? raw('selected') : ''}>${l.native}${l.native !== l.name ? ` — ${l.name}` : ''}</option>`)}`;
}

// Renders a language picker + results list into `container`. onDone(subtitle) after a download.
export async function subtitleSearch(container, { itemId, fileId, lang, onDone }) {
  await ensureLanguages();
  const start = lang || state.prefs?.subtitle_lang || 'en';
  mount(container, html`<div class="sub-search">
    <div class="bar"><select class="input" aria-label="Subtitle language">${languageOptions(start)}</select>
      <button type="button" class="btn" data-go>${icon('search')}Search</button></div>
    <div class="sub-list" aria-live="polite"></div></div>`);
  const select = container.querySelector('select');
  const list = container.querySelector('.sub-list');
  const run = async () => {
    mount(list, html`<p style="color:var(--muted);margin:6px 2px">Searching OpenSubtitles…</p>`);
    let r;
    try {
      r = await api.get(`/api/subtitles/search?item_id=${itemId}${fileId ? `&file_id=${fileId}` : ''}&language=${encodeURIComponent(select.value)}`);
    } catch (ex) {
      mount(list, html`<p class="error-text" style="margin:6px 2px">${ex.message}</p>`);
      return;
    }
    if (!r.results.length) {
      mount(list, html`<p style="color:var(--muted);margin:6px 2px">No ${langName(select.value)} subtitles found for this title.</p>`);
      return;
    }
    mount(list, r.results.map((s, i) => html`<button type="button" class="sub-item" data-i="${i}" ${s.have ? raw('disabled') : ''}>
      <span class="rel">${s.release || 'Subtitle'}</span>
      <span class="meta2">
        ${s.hash_match ? html`<span class="tag-match">Matches your file</span>` : ''}
        <span>${s.downloads.toLocaleString()} downloads</span>
        ${s.hearing_impaired ? html`<span>For the hard of hearing</span>` : ''}
        ${s.machine_translated ? html`<span>Machine translated</span>` : ''}
        ${s.uploaded ? html`<span>${s.uploaded}</span>` : ''}
      </span>
      <span class="get">${s.have ? 'Downloaded' : 'Download'}</span></button>`));
    list.querySelectorAll('.sub-item:not([disabled])').forEach(b => b.addEventListener('click', async () => {
      const s = r.results[Number(b.dataset.i)];
      b.disabled = true;
      b.querySelector('.get').textContent = 'Downloading…';
      try {
        const res = await api.post('/api/subtitles/download', { item_id: itemId, file_id: r.file_id, provider_id: s.provider_id,
          language: r.language, release: s.release, hearing_impaired: s.hearing_impaired });
        b.querySelector('.get').textContent = 'Downloaded';
        toast(`${langName(r.language)} subtitles added`);
        onDone?.(res.subtitle);
      } catch (ex) {
        b.disabled = false;
        b.querySelector('.get').textContent = 'Download';
        toast(ex.message, 'error');
      }
    }));
  };
  container.querySelector('[data-go]').addEventListener('click', run);
  select.addEventListener('change', run);
  run();
}

// Subtitles from a file on this computer: one .srt/.vtt/.ass/.ssa/.sub, or a .zip/.rar/.7z of them (1.31.0).
// The file's own name decides the language where it says one (Film.bg.srt); the picker covers the rest.
// onDone(list) with the tracks that were added.
export const UPLOAD_ACCEPT = '.zip,.rar,.7z,.srt,.vtt,.ass,.ssa,.sub';
export async function subtitleUpload(container, { itemId, fileId, lang, onDone }) {
  await ensureLanguages();
  const start = lang || state.prefs?.subtitle_lang || 'en';
  mount(container, html`<div class="sub-upload">
    <div class="bar"><select class="input" aria-label="Language of the subtitles">${languageOptions(start)}</select>
      <label class="btn">${icon('plus')}Choose a file…<input type="file" accept="${UPLOAD_ACCEPT}" hidden></label></div>
    <p class="note" style="color:var(--muted);margin:6px 2px 0">A .zip, .rar or .7z, or one .srt, .vtt, .ass, .ssa or .sub. A language
      in the file's name (Film.bg.srt) is used; otherwise the one chosen here. From a season's archive only this episode's file is kept.</p>
    <div class="sub-up-out" aria-live="polite"></div></div>`);
  const select = container.querySelector('select');
  const input = container.querySelector('input[type=file]');
  const out = container.querySelector('.sub-up-out');
  input.addEventListener('change', async () => {
    const f = input.files?.[0];
    input.value = '';
    if (!f) return;
    if (f.size > 20 * 1024 * 1024) {             // the server stops reading at 20 MB; say so before sending
      mount(out, html`<p class="error-text" style="margin:6px 2px">That file is larger than 20 MB</p>`);
      return;
    }
    mount(out, html`<p style="color:var(--muted);margin:6px 2px">Adding ${f.name}…</p>`);
    try {
      const r = await api.send(`/api/subtitles/upload?item_id=${itemId}${fileId ? `&file_id=${fileId}` : ''}`
        + `&language=${encodeURIComponent(select.value)}&name=${encodeURIComponent(f.name)}`, f);
      const n = r.added.length;
      mount(out, html`<p style="margin:6px 2px">${n ? `${n} subtitle file${n === 1 ? '' : 's'} added` : 'Nothing new was added'}${
        r.skipped.length ? html`<br><small style="color:var(--muted)">Left out: ${r.skipped.slice(0, 6).map(x => `${x.name} (${x.reason})`).join(', ')}${
          r.skipped.length > 6 ? ` and ${r.skipped.length - 6} more` : ''}</small>` : ''}</p>`);
      if (n) { toast(`${n === 1 ? `${langName(r.added[0].lang)} subtitles` : `${n} subtitle files`} added`); onDone?.(r.added); }
    } catch (ex) {
      mount(out, html`<p class="error-text" style="margin:6px 2px">${ex.message}</p>`);
    }
  });
}

function subLabel(s) {
  const kind = s.provider === 'upload' ? 'Uploaded' : s.downloaded ? 'Downloaded' : s.external ? 'File next to the video' : s.image ? 'Embedded · picture' : 'Embedded';
  return html`<span>${langName(s.lang || s.language)}${s.title ? html` <small>· ${s.title}</small>` : ''}
    ${s.forced ? html` <small>· forced</small>` : ''}${s.hearing_impaired ? html` <small>· SDH</small>` : ''}<br><small>${kind}</small></span>`;
}

export async function openSubtitleDialog(item, file) {
  await ensureLanguages();
  const online = state.features?.subtitles_online;
  const m = modal(html`<h2>Subtitles</h2>
    <div class="sub-have" id="sd-have"></div>
    <h3 style="font:500 18px/1.2 var(--display);margin:0 0 12px">Add from a file</h3>
    <div id="sd-upload" style="margin-bottom:18px"></div>
    <h3 style="font:500 18px/1.2 var(--display);margin:0 0 12px">Find online</h3>
    <div id="sd-search">${online ? '' : html`<p style="color:var(--muted)">Online subtitles are off. An administrator can add an
      OpenSubtitles API key in Settings › Subtitles.</p>`}</div>
    <div class="foot"><button class="btn" data-close>Done</button></div>`, { wide: true });
  const renderHave = () => {
    const subs = file.subtitles || [];
    mount(m.box.querySelector('#sd-have'), subs.length
      ? subs.map(s => html`<div>${subLabel(s)}${s.downloaded ? html`<button class="btn small" data-rm="${s.dl_id}">Remove</button>` : ''}</div>`)
      : html`<p style="color:var(--muted);margin:0">This file has no subtitles yet.</p>`);
    m.box.querySelectorAll('[data-rm]').forEach(b => b.addEventListener('click', async () => {
      if (!await confirmDialog('Remove these subtitles?', 'They can be downloaded again later.', 'Remove', true)) return;
      try {
        await api.del(`/api/subtitles/${b.dataset.rm}`);
        file.subtitles = file.subtitles.filter(s => String(s.dl_id) !== b.dataset.rm);
        renderHave();
      } catch (ex) { toast(ex.message, 'error'); }
    }));
  };
  renderHave();
  subtitleUpload(m.box.querySelector('#sd-upload'), { itemId: item.id, fileId: file.id, onDone: (subs) => {
    file.subtitles = [...(file.subtitles || []), ...subs];
    renderHave();
  } });
  if (online) {
    subtitleSearch(m.box.querySelector('#sd-search'), { itemId: item.id, fileId: file.id, onDone: (sub) => {
      file.subtitles = [...(file.subtitles || []), sub];
      renderHave();
    } });
  }
}
