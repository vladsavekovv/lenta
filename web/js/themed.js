// Themed sections on Home (1.34.0): the band itself, its Explore All page, and the dialog that makes one.
// What goes in them is worked out by the server (themes.py).
import { api } from './api.js';
import { sorting } from './sorting.js';
import { $, cardFor, html, icon, img, isTouch, modal, mount, nfx, posterCard, raw, toast, wideArt } from './ui.js';

const PAINTED = new Set(['christmas', 'halloween', 'easter', 'valentine', 'newyear']);

/** The picture behind it: your own, the theme's, or — with neither — the first film's, blown up until it is only colour. */
function backdrop(t, items) {
  if (t.art) {
    const at = /^\d+ \d+$/.test(t.art_at || '') ? `object-position:${t.art_at.replace(' ', '% ')}%` : '';      // what is worth seeing stays in view
    return html`<img class="th-art${t.art_at ? ' own' : ''}" loading="lazy" src="/api/img/local/${t.art}" style="${at}" alt=""><i class="th-shade" aria-hidden="true"></i>`;
  }
  if (PAINTED.has(t.theme)) return html`<img class="th-art" loading="lazy" src="/img/themes/${t.theme}.jpg" alt="">`;
  const film = (items || []).find(i => i.backdrop);
  return film ? html`<img class="th-art borrowed" loading="lazy" src="${img(film.backdrop, 185)}" alt="">` : '';
}

export const themedCard = (i) => cardFor(i, nfx() ? '' : 'landscape');
export function themedRow(r) {
  const t = r.themed;
  return html`<section class="row themed th-${t.theme}" aria-label="${r.title}">
    ${backdrop(t, r.items)}
    <div class="th-in">
      <div class="th-say"><h2>${r.title}</h2><div class="th-tag"><span>Featured collection</span></div>
        ${t.text ? html`<p>${t.text}</p>` : ''}
        <a class="btn primary th-all" href="#/collection/${r.id}">Explore All</a></div>
      <div class="scroller">
        <button class="scroll-btn prev" data-scroll="-1" aria-label="Scroll left">${icon('back')}</button>
        <div class="track ${nfx() ? 'poster' : 'landscape'}">${r.items.map(themedCard)}</div>
        <button class="scroll-btn next" data-scroll="1" aria-label="Scroll right">${icon('next')}</button>
      </div></div></section>`;
}

export async function collection(id) {
  const r = await api.get(`/api/home/collection/${encodeURIComponent(id)}`);
  const n = r.items.length;
  mount($('#view'), html`<div class="th-page th-${r.themed.theme}">
    <header class="th-head">${backdrop(r.themed, r.items)}
      <div class="th-say"><h1>${r.title}</h1><div class="th-tag"><span>${n} title${n === 1 ? '' : 's'}</span></div>
        ${r.themed.text ? html`<p>${r.themed.text}</p>` : ''}</div></header>
    <div class="page">${n ? html`<div class="grid ${wideArt() && !nfx() ? 'landscape' : 'poster'}">${r.items.map(i => posterCard(i, { captioned: true }))}</div>`
      : html`<div class="empty"><h3>Nothing in here yet</h3><p>No title in these libraries fits this section.</p></div>`}</div></div>`);
}

// ---------------------------------------------------------------------------------------- Settings › Home screen

const day = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });

/** The line under a themed section's name in the list. */
export function describeThemed(x, themes) {
  const t = x.themed, theme = themes.find(k => k.id === t.theme);
  const films = !t.auto ? `${t.pick.length} chosen` : t.pick.length ? `found for you, ${t.pick.length} chosen` : 'found for you';
  const when = t.when === 'always' || !x.dates ? 'All year' : `${day(x.dates.from)} – ${day(x.dates.to)}${x.dates.now ? '' : ' (not on Home now)'}`;
  return [theme?.name || 'Themed', films, when].join(' · ');
}

/** Your libraries, then the one you choose as a wall of small posters: press one and it is in, press again and it is out. */
function picker({ title, video, has, suggested, count, toggle, closed }) {
  const m = modal(html`<header><button type="button" class="btn small" id="pk-back" hidden>${icon('back')}Libraries</button><h2 id="pk-title"></h2>
      <input class="input" id="pk-q" type="search" placeholder="Search" aria-label="Search this library" autocomplete="off" hidden></header>
    <div class="pk-body" id="pk-body"></div>
    <footer><span id="pk-n" aria-live="polite"></span><button type="button" class="btn primary" data-close>Done</button></footer>`, { wide: true, onClose: closed });
  m.box.classList.add('picker');
  const el = (id) => m.box.querySelector(`#${id}`), body = el('pk-body');
  let lib = null, list = [], total = 0, seq = 0, timer = 0, busy = false;
  const say = () => { const n = count(); el('pk-n').textContent = `${n} title${n === 1 ? '' : 's'} in ${title || 'this section'}`; };
  const mark = (b, on) => { b.classList.toggle('in', on); b.setAttribute('aria-pressed', on); };
  const tiles = (from) => list.slice(from).map((i, n) => html`<button type="button" class="pk-film${has(i) ? ' in' : ''}" data-n="${from + n}" aria-pressed="${has(i)}" title="${i.title}${i.year ? ` (${i.year})` : ''}">
    <span class="pk-pic">${i.poster ? html`<img loading="lazy" src="${img(i.poster, 185)}" alt="">` : html`<b>${i.title}</b>`}<i>${icon('check')}</i></span><span class="pk-name">${i.title}</span></button>`);

  const shelves = () => {
    lib = null; ++seq; clearTimeout(timer);
    el('pk-back').hidden = el('pk-q').hidden = true; el('pk-q').value = '';
    el('pk-title').textContent = 'Add titles';
    const fit = suggested();
    mount(body, html`<p class="pk-hint">Choose a library.</p><div class="pk-libs">${video.map(l => html`<button type="button" class="pk-lib" data-shelf="${l.id}">
        <span class="pk-fan"></span><b>${l.name}</b><small>&nbsp;</small></button>`)}
      ${fit.length ? html`<button type="button" class="pk-lib" data-shelf="0"><span class="pk-fan">${fit.slice(0, 3).map(i => i.poster ? html`<img src="${img(i.poster, 185)}" alt="">` : '')}</span>
        <b>Suggestions</b><small>Fit too, no room on Home</small></button>` : ''}</div>`);
    video.forEach(async (l) => {
      const r = await api.get(`/api/libraries/${l.id}/items?sort=rating&limit=3`).catch(() => null);
      const fan = body.querySelector(`[data-shelf="${l.id}"] .pk-fan`);
      if (!r || !fan) return;
      fan.parentNode.querySelector('small').textContent = `${r.total.toLocaleString('en-GB')} ${l.kind === 'shows' ? 'show' : 'film'}${r.total === 1 ? '' : 's'}`;
      mount(fan, html`${r.items.map(i => i.poster ? html`<img src="${img(i.poster, 185)}" alt="">` : '')}`);
    });
    say();
    body.scrollTop = 0;
    body.querySelector('[data-shelf]')?.focus({ preventScroll: true });
  };
  const show = async (again) => {
    if (busy && again) return;
    const mine = ++seq, q = el('pk-q').value.trim(), from = again ? list.length : 0;
    busy = true;
    try {
      let r;
      if (!lib.id) r = { items: suggested() };
      else if (q.length > 1) r = await api.get(`/api/search?limit=120&library=${lib.id}&q=${encodeURIComponent(q)}`).then(s => ({ items: s.titles }));
      else r = await api.get(`/api/libraries/${lib.id}/items?sort=title&limit=90&offset=${from}`);
      if (mine !== seq || !body.isConnected) return;
      list = again ? [...list, ...r.items] : r.items;
      total = r.total ?? list.length;
      if (again) body.querySelector('.pk-films').insertAdjacentHTML('beforeend', html`${tiles(from)}`.toString());
      else {
        mount(body, list.length ? html`<div class="pk-films">${tiles(0)}</div>` : html`<p class="pk-hint">${q ? `Nothing in ${lib.name} for “${q}”.` : `${lib.name} is empty.`}</p>`);
        body.scrollTop = 0;
      }
    } catch (ex) { if (mine === seq) toast(ex.message, 'error'); } finally { if (mine === seq) busy = false; }
    if (mine === seq && list.length < total && body.scrollHeight <= body.clientHeight + 200) show(true);
  };
  body.addEventListener('scroll', () => { if (lib && list.length < total && body.scrollTop + body.clientHeight > body.scrollHeight - 700) show(true); });
  body.addEventListener('click', async (e) => {
    const s = e.target.closest('[data-shelf]'), f = e.target.closest('[data-n]');
    if (s) {
      const id = Number(s.dataset.shelf);
      lib = id ? video.find(l => l.id === id) : { id: 0, name: 'Suggestions' };
      el('pk-back').hidden = false; el('pk-q').hidden = !id;
      el('pk-title').textContent = lib.name;
      mount(body, html`<p class="pk-hint">Loading…</p>`);
      if (id && !isTouch() && !document.documentElement.classList.contains('tv')) el('pk-q').focus();
      await show();
      if (document.activeElement === document.body) body.querySelector('.pk-film')?.focus({ preventScroll: true });
    } else if (f) {
      const on = !f.classList.contains('in');
      mark(f, on);                                              // at once; the section follows
      await toggle(list[Number(f.dataset.n)], on);
      say();
    }
  });
  el('pk-back').addEventListener('click', shelves);
  el('pk-q').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => show(), 200); });
  shelves();
}

/** Make or change one. `done(x)` gets the finished section; `remove()` is called for Delete. */
export function themedDialog(x, { isNew, libs, themes, done, remove }) {
  const t = { theme: 'christmas', text: '', look: '', auto: true, pick: [], drop: [], order: [], when: 'season', from: '', to: '', art: '', ...(x.themed || {}) };
  t.pick = [...t.pick]; t.drop = [...t.drop]; t.order = [...t.order];
  const theme = () => themes.find(k => k.id === t.theme) || themes[0];
  if (isNew) { x.title = theme().title; t.text = theme().text; }
  const video = libs.filter(l => l.kind === 'movies' || l.kind === 'shows');
  const m = modal(html`<h2>${isNew ? 'New themed section' : `Edit ${x.title}`}</h2>
    <form id="th-form">
      <div class="th-themes" role="radiogroup" aria-label="Theme">${themes.map(k => html`<label class="th-theme">
        <input type="radio" name="th-theme" value="${k.id}" ${k.id === t.theme ? raw('checked') : ''}>
        <span class="th-swatch">${PAINTED.has(k.id) ? html`<img src="/img/themes/${k.id}.jpg" alt="">` : icon('palette')}</span><span>${k.name}</span></label>`)}</div>
      <div class="th-preview" id="th-preview" aria-live="polite"></div>
      <div class="th-two">
        <div class="field"><label for="th-title">Title</label><input class="input" id="th-title" maxlength="80" value="${x.title}" required></div>
        <div class="field"><label for="th-when">On Home</label><select class="input" id="th-when">
          <option value="season">Only around the holiday</option><option value="dates">Between two dates</option><option value="always">All year</option></select></div></div>
      <div class="th-two" id="th-dates"><div class="field"><label for="th-from">From</label><input class="input" type="date" id="th-from"></div>
        <div class="field"><label for="th-to">Until</label><input class="input" type="date" id="th-to"></div></div>
      <div class="field"><label for="th-text">Description</label><textarea class="input" id="th-text" rows="2" maxlength="300">${t.text}</textarea>
        <span class="hint">Shown under the title.</span></div>
      <div class="field"><label class="check"><input type="checkbox" id="th-auto" ${t.auto ? raw('checked') : ''}>Find titles for me</label>
        <div id="th-look-f"><input class="input" id="th-look" maxlength="200" value="${t.look}" aria-label="What to look for">
          <span class="hint" id="th-look-h"></span></div></div>
      <div class="field"><label>Background</label><div class="th-bg"><button type="button" class="btn small" id="th-up">${icon('image')}Use your own picture</button>
        <button type="button" class="btn small ghost" id="th-up-x">Use the theme's</button><input type="file" id="th-file" accept="image/jpeg,image/png,image/webp" hidden></div>
        <span class="hint">A wide picture suits it best, 2560 × 680 or larger. LENTA fits any other to it. The words stand on its left side, the titles on its right.</span></div>
      <div class="field"><label>Fill it from</label><div class="lib-checks">${video.map(l => html`<label class="check"><input type="checkbox" data-lib="${l.id}" ${x.libs.includes(l.id) ? raw('checked') : ''}>${l.name}</label>`)}</div></div>
      <p class="error-text" id="th-err"></p>
      <div class="foot">${isNew ? '' : html`<button type="button" class="btn danger" id="th-del" style="margin-right:auto">${icon('trash')}Delete</button>`}
        <button type="button" class="btn" data-close>Cancel</button><button class="btn primary">${isNew ? 'Add section' : 'Apply'}</button></div>
    </form>`, { wide: true });
  const box = m.box, el = (id) => box.querySelector(`#${id}`);
  const chosenLibs = () => [...box.querySelectorAll('[data-lib]')].filter(c => c.checked).map(c => Number(c.dataset.lib));
  const year = new Date().getFullYear();
  if (t.from) el('th-from').value = `${year}-${t.from}`;
  if (t.to) el('th-to').value = `${year}-${t.to}`;

  let items = [], more = [], count = 0, seq = 0, timer = 0, lifted = 0, drag = { on: false };
  const draw = () => {
    if (drag.on) return;                      // under the pointer; it is drawn again when it is put down
    const up = items.find(i => i.id === lifted);
    if (!up) lifted = 0;
    const gone = t.auto ? t.drop.length : 0;
    mount(el('th-preview'), html`${backdrop(t, items)}
      <div class="th-pv"><div class="th-pv-say th-${t.theme}"><h3>${el('th-title').value || 'Title'}</h3><p>${el('th-text').value}</p></div>
        <div class="th-pv-films">${items.map(i => html`<div class="th-film${t.pick.includes(i.id) ? ' mine' : ''}${i.id === lifted ? ' lifted' : ''}" data-film="${i.id}">
          <button type="button" class="th-grab" data-lift="${i.id}" title="${i.title}${i.year ? ` (${i.year})` : ''}" aria-pressed="${i.id === lifted}">
            ${i.backdrop || i.poster ? html`<img src="${img(i.backdrop || i.poster, 342)}" alt="" draggable="false">` : ''}<span>${i.title}</span></button>
          <button type="button" class="th-out" data-out="${i.id}" aria-label="Take ${i.title} out">${icon('close')}</button></div>`)}
          ${items.length ? '' : html`<p class="th-none">${t.auto ? 'Nothing in these libraries fits yet. Try other words, or add titles yourself.' : 'Nothing in here yet. Add your first title.'}</p>`}</div></div>
      <div class="th-pv-do">${up ? html`<b>Now choose where ${up.title} goes</b>
          <button type="button" class="btn small" data-out="${up.id}">${icon('close')}Take it out</button><button type="button" class="btn small" data-lift="${up.id}">Leave it there</button>`
        : html`<button type="button" class="btn th-add-btn" data-open>${icon('plus')}Add titles</button>`}</div>
      <div class="th-pv-foot">${items.length > 1 ? 'Drag a title to move it. ' : ''}${count > items.length ? `${items.length} of ${count} titles on Home, the rest under Explore All` : `${count} title${count === 1 ? '' : 's'}`}
        ${gone ? html`<button type="button" class="link" data-back>Bring back ${gone} taken out</button>` : ''}
        ${t.order.length ? html`<button type="button" class="link" data-unsort>Back to LENTA's order</button>` : ''}</div>`);
  };
  const refresh = async () => {
    const mine = ++seq;
    try {
      const r = await api.post('/api/home/themed', { themed: t, libs: chosenLibs(), id: x.id });
      if (mine !== seq || !box.isConnected) return;
      items = r.items; more = r.more || []; count = r.count;
      draw();
    } catch (ex) { if (mine === seq) el('th-err').textContent = ex.message; }
  };
  const later = () => { clearTimeout(timer); timer = setTimeout(refresh, 300); };
  const sync = () => {
    const seasonal = theme().season;
    el('th-when').querySelector('[value="season"]').disabled = !seasonal;
    el('th-when').querySelector('[value="season"]').hidden = !seasonal;
    if (!seasonal && t.when === 'season') t.when = 'always';
    el('th-when').value = t.when;
    el('th-dates').hidden = t.when !== 'dates';
    el('th-look-f').hidden = !t.auto;
    el('th-look').placeholder = t.theme === 'custom' ? 'e.g. World War II, 80s action, boxing' : `${theme().name} films`;
    el('th-look-h').textContent = t.theme === 'custom' ? 'Say what belongs here: a subject, a genre, years or a person.'
      : `Leave empty for everything that suits ${theme().name}, or be more exact: "${theme().name} comedies".`;
    el('th-up-x').hidden = !t.art;
  };

  /** Put a title where another one is; those between make room. What is on Home now is then the order you gave it. */
  const place = (id, at) => {
    const ids = items.map(i => i.id), from = ids.indexOf(id);
    lifted = 0;
    if (from >= 0 && at !== from) {
      items.splice(at, 0, ...items.splice(from, 1));
      const now = items.map(i => i.id);
      t.order = [...now, ...t.order.filter(i => !now.includes(i))];
    }
    draw(); refresh();
  };

  box.querySelectorAll('[name="th-theme"]').forEach(r => r.addEventListener('change', () => {
    // The words that came with the last theme go with it; words you wrote yourself stay.
    const was = theme();
    t.theme = r.value;
    if (!el('th-title').value.trim() || el('th-title').value === was.title) el('th-title').value = theme().title;
    if (!el('th-text').value.trim() || el('th-text').value === was.text) el('th-text').value = theme().text;
    if (theme().season && t.when === 'always' && isNew) t.when = 'season';
    t.text = el('th-text').value;
    sync(); refresh();
  }));
  el('th-title').addEventListener('input', draw);
  el('th-text').addEventListener('input', () => { t.text = el('th-text').value; draw(); });
  el('th-when').addEventListener('change', () => { t.when = el('th-when').value; sync(); });
  el('th-auto').addEventListener('change', () => { t.auto = el('th-auto').checked; sync(); refresh(); });
  el('th-look').addEventListener('input', () => { t.look = el('th-look').value; later(); });
  box.querySelectorAll('[data-lib]').forEach(c => c.addEventListener('change', refresh));
  el('th-preview').addEventListener('click', (e) => {
    if (drag.ended()) return;                                  // the click that ends a drag is not a click
    const b = e.target.closest('[data-out]'), l = e.target.closest('[data-lift]');
    if (e.target.closest('[data-open]')) { openAdd(); return; }
    if (l) {                                                   // without dragging: one press takes it, the next says where
      const id = Number(l.dataset.lift);
      if (lifted && lifted !== id) { place(lifted, items.findIndex(i => i.id === id)); return; }
      lifted = lifted ? 0 : id;
      draw();
      el('th-preview').querySelector(`.th-grab[data-lift="${id}"]`)?.focus({ preventScroll: true });
      return;
    }
    if (b) {
      const id = Number(b.dataset.out);
      lifted = 0;
      t.pick = t.pick.filter(i => i !== id); t.order = t.order.filter(i => i !== id);
      if (t.auto && !t.drop.includes(id)) t.drop.push(id);
    } else if (e.target.closest('[data-back]')) t.drop = [];
    else if (e.target.closest('[data-unsort]')) t.order = [];
    else return;
    refresh();
  });

  drag = sorting(el('th-preview'), { grid: '.th-pv-films', tile: '.th-film', grab: '.th-grab', begin: () => { lifted = 0; }, put: (from, at) => place(items[from].id, at) });

  const openAdd = () => {
    let n = 0;                                                  // how many this time: they arrive in the order you press them
    const same = (i) => items.some(k => k.id === i.id || (k.title === i.title && k.year === i.year)) || t.pick.includes(i.id);
    picker({ title: el('th-title').value, video, has: same, suggested: () => more, count: () => count, closed: () => refresh(),
      toggle: async (i, on) => {
        const gone = new Set([i.id, ...items.filter(k => k.title === i.title && k.year === i.year).map(k => k.id)]);
        t.pick = t.pick.filter(k => !gone.has(k)); t.order = t.order.filter(k => !gone.has(k));
        if (on) {
          // In front of what LENTA found, so that you see it arrive; or last in a list you are filling yourself.
          const put = (list, at) => list.splice(at, 0, i.id), end = !t.auto && count < 12, at = Math.min(n++, 11);
          put(t.pick, end ? t.pick.length : at);
          if (t.order.length) put(t.order, end ? t.order.length : at);
          t.drop = t.drop.filter(k => !gone.has(k));
          const lib = box.querySelector(`[data-lib="${i.library_id}"]`);   // from a library that wasn't ticked: it is now
          if (lib) lib.checked = true;
        } else {
          n = Math.max(0, n - 1);
          if (t.auto) t.drop.push(...[...gone].filter(k => !t.drop.includes(k)));
        }
        await refresh();
      } });
  };

  sync(); draw(); refresh();

  // your own background
  el('th-up').addEventListener('click', () => el('th-file').click());
  el('th-up-x').addEventListener('click', () => { t.art = t.art_at = ''; sync(); draw(); });
  el('th-file').addEventListener('change', async () => {
    const f = el('th-file').files[0];
    if (!f) return;
    const b = el('th-up');
    b.disabled = true;
    try { Object.assign(t, await api.send('/api/admin/home/theme-art', f)); sync(); draw(); } catch (ex) { toast(ex.message, 'error'); }
    b.disabled = false; el('th-file').value = '';
  });

  // OK on a remote is Enter, and Enter on a tick box — or, on a television, in a field — would send the whole form.
  el('th-form').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.matches('input[type=radio], input[type=checkbox]')) { e.preventDefault(); e.target.click(); }
    else if (e.key === 'Enter' && e.target.matches('input') && document.documentElement.classList.contains('tv')) e.preventDefault();
  });
  el('th-del')?.addEventListener('click', () => { m.close(); remove(); });
  el('th-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const err = el('th-err'), ids = chosenLibs();
    if (!ids.length) { err.textContent = 'Tick at least one library.'; return; }
    if (!t.auto && !t.pick.length) { err.textContent = 'Add at least one title, or let LENTA find them.'; return; }
    if (t.theme === 'custom' && t.auto && !t.look.trim() && !t.pick.length) { err.textContent = 'Say what to look for, or add titles yourself.'; return; }
    if (t.when === 'dates') {
      t.from = el('th-from').value.slice(5); t.to = el('th-to').value.slice(5);
      if (!t.from || !t.to) { err.textContent = 'Fill in both dates.'; return; }
    }
    x.title = el('th-title').value.trim(); x.libs = ids; x.rule = 'themed'; x.themed = t; x.genre = ''; x.channels = [];
    x.dates = null;
    m.close();
    done(x);
  });
}
