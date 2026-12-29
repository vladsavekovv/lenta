// Settings › Activity (1.38.0): who watched what, where, when, and how well it went. The administrator sees everybody;
// everybody else has "My activity", with their own and nobody else's. The numbers are counted by server/lenta/api_activity.py.
import { api } from './api.js';
import { refreshView, state } from './app.js';
import { confirmDialog, esc, fmtBytes, html, icon, isPhone, modal, mount, raw, toast } from './ui.js';

const PEOPLE = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#9887ef', '#8a8595'];      // by who joined first, and kept
const KIND = { film: ['Films', '#d28e05'], series: ['Series', '#e24d8b'], live: ['Live TV', '#9887ef'], music: ['Music', '#00a888'], book: ['Audiobooks', '#e76624'] };
const HELP = '#0aac23', BLUE = '#338ced', BAD = '#eb6263';
const SENT = { direct: ['Direct', '#86bdf6'], remux: ['Repackaged', '#338ced'], transcode: ['Converted', '#164f94'] };
const RAMP = ['#0f0c18', '#10294a', '#164277', '#1f60ab', '#338ced', '#86bdf6'];
const RANGES = [['day', 'Today'], ['7', '7 days'], ['30', '30 days'], ['365', '12 months'], ['all', 'All']];
const WHY = {
  seats_full: 'all TV addresses in use', not_started: 'did not start', picture_refused: 'this screen cannot show the picture', cannot_decode: 'this screen cannot show the picture', gave_up: 'closed before the picture came',
  stream_stopped: 'the stream stopped', no_file: 'no file', switched_off: 'the source is switched off', scanning: 'a scan was running', no_signal: 'no signal', timeout: 'the device did not answer in time', expired: 'the device was not listening', failed: 'did not work',
  nothing: 'nothing by that name', several: 'more than one fits', stalled: 'the picture did not move', error: 'an error on the page', not_playing: 'nothing was playing', moved_on: 'something else was opened first', not_found: 'nothing online', online_off: 'OpenSubtitles is not set up',
  limit: 'the day\'s downloads are used up', rejected: 'OpenSubtitles refused the sign-in', unreachable: 'could not be reached', not_listed: 'not in this file', wrong_password: 'wrong password',
};
const DID = {
  open: 'Opened', pause: 'Paused', play: 'Played on', seek: 'Jumped', stop: 'Stopped', subtitles: 'Changed the subtitles', audio: 'Changed the sound track', next: 'Next episode', previous: 'Previous episode', skip_intro: 'Skipped the intro',
  volume: 'Changed the volume', mute: 'Sound off or on', minimize: 'Made the player small', expand: 'Made the player full size', quality: 'Changed the quality', find: 'Looked for', guide: 'Searched the TV guide', download: 'Downloaded subtitles', signin: 'Signed in',
};

let tick = null, drawn = [], who = {}, zone = '';
try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch { /* an old television: the server's own */ }

// ---------------------------------------------------------------- words
const day0 = (t) => { const d = new Date(t * 1000); d.setHours(0, 0, 0, 0); return d.getTime() / 1000; };
const two = (n) => String(n).padStart(2, '0');
const clock = (t) => { const d = new Date(t * 1000); return `${two(d.getHours())}:${two(d.getMinutes())}`; };
const date = (t, o = { day: 'numeric', month: 'short' }) => new Date(t * 1000).toLocaleDateString('en-GB', o);
const longDay = (t) => date(t, { weekday: 'long', day: 'numeric', month: 'long' });
const iso = (t) => { const d = new Date(t * 1000); return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`; };
const isoT = (s) => new Date(`${s}T12:00:00`).getTime() / 1000;
const when = (t) => (t >= day0(Date.now() / 1000) ? clock(t) : `${date(t)}, ${clock(t)}`);
const len = (s) => { const m = Math.round(s / 60); return !s ? '0 min' : m < 1 ? `${Math.round(s)} s` : m < 60 ? `${m} min` : m < 6000 ? `${Math.floor(m / 60)} h ${two(m % 60)}` : `${Math.round(m / 60)} h`; };
const hrs = (s) => (s < 36000 ? len(s) : `${Math.round(s / 3600)} h`);
const secs = (ms) => (ms == null ? '–' : `${(ms / 1000).toFixed(1)} s`);
const pct = (x) => `${Math.round(x * 100)}%`;
const n1 = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const reason = (r) => WHY[r] || String(r || '').replace(/_/g, ' ');
const change = (c, words = 'on before') => (c == null ? '' : html`<span class="${c >= 0 ? 'up' : 'down'}">${c >= 0 ? '▲' : '▼'} ${Math.abs(Math.round(c * 100))}%</span> ${words}`);
const dot = (c) => html`<i class="ax-dot" style="background:${c}"></i>`;
const colour = (id) => who[id]?.color || PEOPLE[6];
const name = (id) => who[id]?.name || 'Somebody';

function people(users) {
  who = {};
  users.slice().sort((a, b) => a.id - b.id).forEach((u, i) => { who[u.id] = { ...u, color: PEOPLE[Math.min(i, 6)] }; });
}

// ---------------------------------------------------------------- addresses: every choice is in the address, so Back works
let at = { page: 'activity', q: new URLSearchParams() };
const mine = () => at.page === 'my-activity';
const base = () => (mine() ? '/api/activity/me' : '/api/admin/activity');
const get = (k) => at.q.get(k) || '';
function link(change = {}) {
  const q = new URLSearchParams();
  const keep = { ...Object.fromEntries(['tab', 'user', 'key', 'range', 'from', 'to', 'device', 'kind', 'how', 'q'].map((k) => [k, get(k)])), ...change };
  for (const [k, v] of Object.entries(keep)) if (v !== '' && v != null && !(k === 'range' && v === '30')) q.set(k, v);
  const s = q.toString();
  return `#/settings/${at.page}${s ? `?${s}` : ''}`;
}
const fresh = (change) => link({ tab: '', user: '', key: '', device: '', kind: '', how: '', q: '', ...change });
const timeQuery = (more = {}) => {
  const q = new URLSearchParams({ range: get('range') || '30', tz: zone });
  if (get('from')) { q.set('from', get('from')); q.set('to', get('to') || get('from')); }
  for (const [k, v] of Object.entries(more)) if (v) q.set(k, v);
  return q.toString();
};
const history_ = (more) => (mine() ? link({ tab: 'history', device: '', kind: '', how: '', q: '', ...more }) : fresh({ tab: 'history', user: get('user'), ...more }));

// Back goes to the page one came from, with the choices it had. The browser's own Back takes the choices back one by one;
// this one leaves the page, also when it was opened straight from an address.
let trail = [];
function been(view) {
  const place = [at.page, view, get('user'), get('key'), view === 'user' ? get('tab') : ''].join('|'), n = view === 'overview' || (mine() && view === 'user' && !get('tab')) ? 0 : trail.findIndex((x) => x.place === place);
  if (n >= 0) trail = trail.slice(0, n);
  trail.push({ place, href: location.hash });
}
const back = () => {
  const from = trail[trail.length - 2], top = trail.length < 2 && (mine() ? !get('tab') : !get('tab') && !get('user') && !get('key'));
  return top ? '' : html`<p class="ax-back"><a class="btn small" href="${from ? from.href : get('user') && get('tab') ? fresh({ user: get('user') }) : fresh({})}">‹ Back</a></p>`;
};

// ---------------------------------------------------------------- pieces
const initials = (t) => t.replace(/^The /, '').split(/\s+/).slice(0, 2).map((w) => w[0] || '').join('').toUpperCase();
const hue = (t) => { let h = 7; for (const c of t) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h % 360; };
const poster = (p, small = '') => html`<div class="ax-po ${small}" style="background:linear-gradient(160deg,hsl(${hue(p.title)},45%,34%),hsl(${(hue(p.title) + 40) % 360},50%,14%))">${p.channel_id
  ? html`<img src="/api/livetv/channels/${p.channel_id}/logo" alt="" style="object-fit:contain;padding:${small ? 3 : 6}px" data-fall="${initials(p.title)}">` : p.poster ? html`<img src="${p.poster}" alt="" data-fall="${initials(p.title)}">` : initials(p.title)}</div>`;
const face = (id) => html`<div class="ax-av" style="background:${colour(id)}">${name(id)[0]}</div>`;
const panel = (cls, title, sub, body, right = '') => html`<section class="ax-p ${cls}"><h3>${title}${right ? html`<small>${right}</small>` : ''}</h3>${sub ? html`<p class="sub">${sub}</p>` : ''}<div class="bd">${body}</div></section>`;
const kpi = (cls, label, value, under) => html`<section class="ax-p ax-k ${cls}"><div class="l">${label}</div><div class="v">${value}</div><div class="l">${under || raw('&nbsp;')}</div></section>`;
const legend = (rows) => html`<div class="ax-lg">${rows.map(([n, c]) => html`<span>${dot(c)}${n}</span>`)}</div>`;
const none = (text) => html`<p class="none">${text}</p>`;
const bar = (label, value, parts, { href, pic } = {}) => { const inner = html`${pic || ''}<span class="in"><span class="t"><span class="n ell">${label}</span><span class="q">${value}</span></span><span class="b">${parts.filter((p) => p[0] > 0.2).map(([w, c]) => html`<i style="width:${w.toFixed(1)}%;background:${c}"></i>`)}</span></span>`;
  return href ? html`<a class="ax-hb" href="${href}">${inner}</a>` : html`<div class="ax-hb">${inner}</div>`; };
const mode = (m) => (SENT[m] ? html`<span class="pill ${m === 'transcode' ? 'accent' : 'green'}">${SENT[m][0]}</span>` : '');
const most = (rows, n = 6, pics = true) => (rows.length ? rows.slice(0, n).map((r) => bar(r.title, hrs(r.watched_s), [[r.watched_s / rows[0].watched_s * 100, BLUE]], { href: history_({ q: r.title }), pic: pics ? poster(r, 's') : null })) : none('Nothing in this time.'));
const split = (row, total) => Object.entries(row).sort((a, b) => a[0] - b[0]).map(([id, s]) => [s / total * 100, colour(id)]);
const chart = (id, h) => html`<div data-chart="${id}" style="min-height:${h}px"></div>`;
const every = () => Object.values(who).sort((a, b) => a.id - b.id);
const ofPeople = () => legend(every().map((u) => [u.name, u.color]));
const ofKinds = (kinds) => legend(Object.keys(KIND).filter((k) => kinds[k]).map((k) => KIND[k]));

function ended(p) {
  if (p.how === 'on') return html`<span class="ax-st"><i class="ax-on"></i>On now</span>`;
  if (p.how === 'failed') return html`<span class="ax-st" style="color:#ff9d8a">${reason(p.failed)}</span>`;
  if (p.how === 'finished') return html`<span class="ax-st">✓ Finished</span>`;
  if (p.how === 'watched' || p.part == null) return html`<span class="ax-st mut">Turned off</span>`;
  return html`<span class="ax-st mut"><span class="m"><i style="width:${Math.min(100, p.part * 100)}%"></i></span>at ${pct(p.part)}</span>`;
}
const helped = (p) => (p.key ? html`<span class="mut" style="display:flex;align-items:center">${dot(HELP)}by ${p.key}</span>` : '');
const line = (p, showWho, on) => html`<tr class="go ${on ? 'on' : ''}" data-play="${p.id}" tabindex="0">${showWho ? html`<td class="x"><span class="ax-st">${dot(colour(p.user_id))}${name(p.user_id)}</span></td>` : ''}
  <td><div class="wh">${poster(p, 's')}<span>${p.title}${p.sub ? html`<br><span class="mut">${p.sub}</span>` : ''}</span></div></td><td class="x">${p.device}${helped(p)}</td>
  <td class="x" style="white-space:nowrap">${clock(p.started)} – ${p.how === 'on' ? 'now' : clock(p.ended)}</td><td class="r">${len(p.watched_s)}</td><td>${ended(p)}</td></tr>`;
function plays(rows, { showWho = !mine(), days = null, on = 0 } = {}) {
  if (!rows.length) return none('Nothing yet in this time.');
  let last = '';
  return html`<table class="ax-t"><thead><tr>${showWho ? html`<th class="x">Who</th>` : ''}<th>What</th><th class="x">Where</th><th class="x">When</th><th class="r">Watched</th><th>How it ended</th></tr></thead><tbody>
    ${rows.map((p) => { const d = p.day || iso(p.started), head = d !== last; last = d; return html`${head ? html`<tr class="day"><td colspan="6">${longDay(isoT(d))}${days?.[d] ? ` · ${len(days[d])} altogether` : ''}</td></tr>` : ''}${line(p, showWho, p.id === on)}`; })}</tbody></table>`;
}

function liveCard(p, big = false) {
  const on = p.programme, now = Date.now() / 1000;
  const part = on ? (now - on.start) / (on.stop - on.start) : p.duration_s ? p.to_s / p.duration_s : 0;
  const words = { paused: p.paused_since ? `Paused ${len(now - p.paused_since)}` : 'Paused', buffering: 'Waiting for the picture', idle: 'Waiting for the picture' }[p.state];
  return html`<div class="ax-lc ${big ? 'big' : ''}">${poster(p)}<div class="tx"><b class="ell">${p.title}</b><div class="mut ell">${on ? on.title : p.sub || (p.kind === 'film' ? 'Film' : KIND[p.kind][0])}${p.episode ? ` · ${p.episode}` : ''}</div>
    <div class="ax-who">${dot(colour(p.user_id))}${mine() ? '' : `${name(p.user_id)} · `}${p.device}</div>
    ${on || p.duration_s ? html`<div class="ax-mt ${p.state === 'playing' ? '' : 'off'}"><i style="width:${Math.max(1, Math.min(100, part * 100)).toFixed(1)}%"></i></div>` : ''}
    <div class="mut">${words ? `${words} · ` : ''}${on ? `${clock(on.start)} – ${clock(on.stop)}` : p.duration_s ? `${len(p.to_s || 0)} of ${len(p.duration_s)}` : `on for ${len(now - p.started)}`}</div>
    <div style="margin-top:7px">${mode(p.mode)} <span class="mut" style="margin-left:4px">${[p.quality && p.quality !== 'original' ? p.quality : '', p.rate ? `${(p.rate / 1e6).toFixed(p.rate < 1e7 ? 1 : 0)} Mbit/s` : '', p.start_ms ? `picture after ${secs(p.start_ms)}` : '', p.stalls ? n1(p.stalls, 'stop', 'stops') : ''].filter(Boolean).join(' · ')}</span></div>
    ${p.key ? html`<div class="ax-who">${dot(HELP)}Started by ${p.key}</div>` : ''}</div></div>`;
}
const liveList = (d) => html`${d.live.length ? d.live.map((p) => liveCard(p)) : none(mine() ? 'You are not watching anything at the moment.' : 'Nobody is watching anything at the moment.')}
  ${d.server ? html`<div style="padding:4px 6px">${d.server.tv.map((t) => html`<div class="mut">${t.name}: channels at once</div><div style="font:400 26px/1.3 var(--display);margin-bottom:8px">${t.in_use} <span class="mut" style="font-size:15px">of ${t.seats}</span></div>`)}
    <div class="mut">Graphics card</div><div style="font:400 26px/1.3 var(--display)">${n1(d.server.converting, 'conversion', 'conversions')}</div></div>` : ''}`;

/** Watching, here, or away: said in words, and with a dot that says it from across the room. */
function presence(u, live, watched = true) {
  if (live) return html`<i class="ax-on" style="margin-left:0"></i>${live.state === 'paused' ? 'Paused' : 'Watching now'}`;
  if (u?.online) return html`<i class="ax-on" style="margin-left:0"></i>Online${u.devices.length ? ` · ${u.devices.slice(0, 2).join(', ')}` : ''}`;
  return html`<i class="ax-on off" style="margin-left:0"></i>Offline${u?.seen ? ` · last here ${when(u.seen)}` : watched ? '' : ' · has not been here yet'}`;
}
const helperHere = (on, last) => html`<i class="ax-on ${on ? '' : 'off'}" style="margin-left:0"></i>${on ? 'Online' : 'Offline'}${last ? ` · last asked ${when(last)}` : ''}`;

function did(e, on = '') {
  const what = e.title ? html`<b>${e.title}</b>${e.sub ? ` ${e.sub}` : ''}` : '';
  if (e.what === 'find' || e.what === 'guide') return html`${DID[e.what]} “${e.detail}”${e.reason ? `: ${reason(e.reason)}` : e.title ? html`: ${what}` : ''}`;
  const said = { volume: () => `Volume ${Math.round(Number(e.detail) * 100)}%`, download: () => html`Downloaded ${e.detail} subtitles for ${what}`, subtitles: () => `Subtitles: ${e.detail || 'changed'}`, audio: () => `Sound track: ${e.detail || 'changed'}`,
    signin: () => (e.ok ? 'Signed in' : 'Wrong password'), open: () => html`Opened ${what || (e.detail ? 'a page' : 'something')}` }[e.what];
  return html`${said ? said() : DID[e.what] || e.what}${on}${!e.ok && e.what !== 'signin' ? `: ${reason(e.reason)}` : ''}`;
}
function feed(e) {
  const on = e.device ? ` on ${e.device}` : '', what = html`<b>${e.title}</b>${e.sub ? ` ${e.sub}` : ''}`, me = mine() ? 'You' : name(e.user_id);
  if (e.what === 'started') return [e.key ? HELP : colour(e.user_id), html`${e.key ? `${e.key} started ` : `${me} started `}${what}${on}${e.key && !mine() ? ` for ${me}` : ''}`];
  if (e.what === 'finished') return [colour(e.user_id), html`${me} finished ${what}`];
  if (e.what === 'failed') return [BAD, html`${what}${on} did not start for ${me}: ${reason(e.reason)}`];
  if (e.what === 'signin') return [e.ok ? colour(e.user_id) : BAD, e.ok ? html`${me} signed in${on}` : html`Wrong password for ${me}${on}${e.detail ? `, from ${e.detail}` : ''}`];
  if (e.key) return [e.ok ? HELP : BAD, html`${e.key}: ${did(e, e.what === 'find' || e.what === 'guide' ? '' : on)}`];
  return [colour(e.user_id), html`${me}: ${did(e, on)}`];
}
const feedList = (rows) => (rows.length ? rows.map((e) => { const [c, text] = feed(e); return html`<div class="ax-fd"><time>${when(e.at)}</time>${dot(c)}<span>${text}</span></div>`; }) : none('Nothing has happened yet.'));

const BULB = raw('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3Z"/></svg>');
function note(n) {
  const me = mine() ? 'You' : name(n.user_id);
  switch (n.what) {
    case 'pace': return html`${me} watch${mine() ? '' : 'es'} <b>${n.title}</b>, about ${Math.round(n.a_week)} episodes a week. ${n1(n.left, 'is', 'are')} left: at this pace it ends around ${date(n.ends, { day: 'numeric', month: 'long' })}.`;
    case 'left': return html`${n.n} films and episodes were left in the first quarter${mine() || n.of_them === n.n ? '' : `, ${n.of_them} of them by ${me}`}.`;
    case 'converts': return html`On <b>${n.device}</b> ${pct(n.share)} of films and episodes had to be converted${n.why ? `. Mostly: ${n.why}` : ''}.`;
    case 'channel_stops': return html`<b>${n.title}</b> stood still ${n.n} times, about ${n.an_hour} times an hour.`;
    case 'slow_start': return html`<b>${n.device}</b> waits ${n.s} s for the picture. ${n.best} waits ${n.best_s} s.`;
    case 'unopened': return html`<b>${n1(n.n, 'film', 'films')} (${fmtBytes(n.size)})</b> ${n.n === 1 ? 'has' : 'have'} not been opened by anybody.`;
    case 'wrong_passwords': return html`Somebody tried a wrong password for <b>${me}</b> ${n.n} times.`;
    case 'asked': return html`“${n.words}” was asked for ${n.n} times and LENTA has nothing by that name.`;
    default: return n.what;
  }
}
const notes = (rows) => (rows.length ? rows.map((n) => html`<div class="ax-ins">${BULB}<div>${note(n)}</div></div>`) : none('Nothing stands out yet. This fills up as LENTA sees more.'));

// ---------------------------------------------------------------- charts: SVG drawn to the width there is
const tip = (s) => `data-tip="${esc(s)}"`;
const rows2 = (head, rows) => `<b>${esc(head)}</b>${rows.map(([n, c, v]) => `<div class="ax-row"><span><i class="ax-dot" style="background:${c}"></i>${esc(n)}</span><span>${esc(v)}</span></div>`).join('')}`;
const HOUR = 3600;

/** Bars, one for each day (or hour, week, month). `series`: [key, name, colour]. */
function stacked(W, H, c, series, { count = false } = {}) {
  const L = 34, B = 24, T = 10, iw = W - L - 4, ih = H - B - T, unit = count ? 1 : HOUR, days = c.by.map((d) => series.map(([k]) => (d[k] || 0) / unit));
  const max = Math.max(count ? 5 : 1, ...days.map((v) => v.reduce((a, b) => a + b, 0)));
  const step = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000].find((s) => max / s <= 5) || 5000;
  const top = Math.ceil(max / step) * step, bw = iw / days.length, w = Math.min(26, bw - (days.length > 40 ? 1 : 4));
  let o = '';
  for (let y = 0; y <= top + 0.001; y += step) { const Y = T + ih - y / top * ih; o += `<line x1="${L}" x2="${W}" y1="${Y}" y2="${Y}" stroke="#fff" stroke-opacity=".08"/><text x="${L - 8}" y="${Y + 4}" text-anchor="end">${step < 1 ? y.toFixed(1) : y}</text>`; }
  const label = (t) => (c.step === 'hour' ? clock(t) : c.step === 'month' ? date(t, { month: 'short' }) : date(t));
  const full = (t) => (c.step === 'hour' ? `${clock(t)} – ${clock(t + HOUR)}` : c.step === 'month' ? date(t, { month: 'long', year: 'numeric' }) : c.step === 'week' ? `The week from ${date(t)}` : longDay(t + 43200));
  const each = Math.max(1, Math.ceil(days.length * 58 / iw));
  days.forEach((v, i) => {
    let y = T + ih; const x = L + i * bw + (bw - w) / 2, sum = v.reduce((a, b) => a + b, 0), last = v.reduce((n, s, k) => (s > 0 ? k : n), -1), t = c.at[i];
    const said = rows2(full(t), sum ? [...series.map(([, n, col], k) => [n, col, count ? v[k] : len(v[k] * HOUR), v[k]]).filter((r) => r[3]), ...(v.filter((s) => s > 0).length > 1 ? [['Altogether', 'transparent', count ? sum : len(sum * HOUR)]] : [])] : [['Nothing', 'transparent', '']]);
    o += `<g class="day ${sum && c.step === 'day' && !count ? 'hit' : ''}" ${sum && c.step === 'day' && !count ? `data-day="${iso(t + 43200)}"` : ''} ${tip(said)}><rect class="bg" x="${L + i * bw}" y="${T}" width="${bw}" height="${ih}" fill="#fff" opacity="0"/>`;
    v.forEach((s, k) => { if (!s) return; const h = Math.max(2, s / top * ih - 2), r = k === last ? Math.min(4, h, w / 2) : 0; y -= h + 2; o += `<path d="M${x},${y + h + 1}V${y + 1 + r}q0,${-r} ${r},${-r}H${x + w - r}q${r},0 ${r},${r}V${y + h + 1}Z" fill="${series[k][2]}"/>`; });
    o += '</g>';
    if ((days.length - 1 - i) % each === 0) o += `<text x="${i === days.length - 1 ? W : L + (i + 0.5) * bw}" y="${H - 6}" text-anchor="${i === days.length - 1 ? 'end' : 'middle'}">${label(c.step === 'hour' ? t : t + 43200)}</text>`;
  });
  return `<svg width="${W}" height="${H}">${o}</svg>`;
}

const WEEK = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], WEEKDAY = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const shade = (v, max) => RAMP[v ? Math.min(5, 1 + Math.floor(v / max * 4.99)) : 0];
const lessMore = `<div class="ax-lg end"><em>less</em>${RAMP.map((x) => `<i class="ax-dot" style="background:${x}"></i>`).join('')}<em>more</em></div>`;
function heat(W, m, count = false) {
  const L = 38, c = (W - L) / 24, h = Math.min(26, Math.max(14, c * 1.35)), max = Math.max(1, ...m.map((r) => Math.max(...r)));
  let o = '';
  m.forEach((r, d) => {
    o += `<text x="0" y="${d * (h + 3) + h / 2 + 4}">${WEEK[d]}</text>`;
    r.forEach((v, x) => { o += `<rect x="${L + x * c}" y="${d * (h + 3)}" width="${c - 2.5}" height="${h}" rx="3" fill="${shade(v, max)}" ${tip(`<b>${WEEKDAY[d]}, ${two(x)}:00 – ${two((x + 1) % 24)}:00</b><br>${v ? (count ? n1(v, 'time', 'times') : len(v * 60)) : 'Nothing'}`)}/>`; });
  });
  const y = 7 * (h + 3) + 14;
  for (let x = 0; x < 24; x += 3) o += `<text x="${L + x * c}" y="${y}">${two(x)}</text>`;
  return `<svg width="${W}" height="${y + 6}">${o}</svg>${lessMore}`;
}

function calendar(W, days, first) {
  const from = isoT(first), off = (new Date(from * 1000).getDay() + 6) % 7, L = 34, cols = Math.ceil((365 + off) / 7), c = (W - L) / cols, max = Math.max(3 * HOUR, ...Object.values(days));
  let o = '', month = -1;
  for (let i = 0; i < 365; i++) {
    const d = new Date(from * 1000); d.setDate(d.getDate() + i);
    const t = d.getTime() / 1000, key = iso(t), s = days[key] || 0, n = i + off, x = L + Math.floor(n / 7) * c, y = 18 + n % 7 * c;
    if (d.getMonth() !== month && d.getDate() < 8) { o += `<text x="${x}" y="11">${date(t, { month: 'short' })}</text>`; month = d.getMonth(); }
    o += `<rect class="${s ? 'hit' : ''}" ${s ? `data-day="${key}"` : ''} x="${x}" y="${y}" width="${Math.max(2, c - 3)}" height="${Math.max(2, c - 3)}" rx="${c > 12 ? 3 : 1}" fill="${shade(s, max)}" ${tip(`<b>${longDay(t)}</b><br>${s ? len(s) : 'Nothing'}`)}/>`;
  }
  if (c > 9) ['Mon', 'Wed', 'Fri', 'Sun'].forEach((d, i) => { o += `<text x="0" y="${18 + i * 2 * c + c / 2 + 3}">${d}</text>`; });
  return `<svg width="${W}" height="${20 + 7 * c}">${o}</svg>${lessMore}`;
}

/** What was on, line by line, between two times. rows: [{ n, sub, a0, a: plays }] — a0 moves each line's own day under the same hours. */
function lanes(W, rows, from, to, paint, { L = 124, h = 32 } = {}) {
  const x = (t) => L + (Math.max(from, Math.min(to, t)) - from) / (to - from) * (W - L), top = 22, H = top + rows.length * (h + 10), now = Date.now() / 1000;
  const hours = (to - from) / HOUR, step = [1, 2, 3, 4, 6].find((s) => (W - L) / hours * s >= 44) || 6;
  let o = '';
  for (let t = from; t < to; t += step * HOUR) o += `<line x1="${x(t)}" x2="${x(t)}" y1="${top - 4}" y2="${H}" stroke="#fff" stroke-opacity=".07"/><text x="${x(t) + 3}" y="11">${clock(t)}</text>`;
  rows.forEach((r, i) => {
    const y = top + i * (h + 10), move = r.a0 ? from - r.a0 : 0, fit = Math.floor((L - 12) / 7);
    o += `<text class="s" x="0" y="${y + h / 2 + (r.sub ? -2 : 4)}">${esc(r.n.length > fit ? `${r.n.slice(0, fit - 1)}…` : r.n)}</text>${r.sub ? `<text x="0" y="${y + h / 2 + 13}">${esc(r.sub)}</text>` : ''}<rect x="${L}" y="${y}" width="${W - L}" height="${h}" rx="5" fill="#fff" fill-opacity=".03"/>`;
    r.a.forEach((p) => {
      const a = p.started + move, b = p.ended + move;
      if (b < from || a > to) return;
      const X = x(a), w = Math.max(4, x(b) - X - 2), said = p.title + (p.kind === 'series' && p.sub ? ` ${p.sub}` : ''), room = Math.floor((w - 14 - (p.key ? 14 : 0)) / 7);
      o += `<g class="hit" data-play="${p.id}" ${tip(`<b>${esc(p.title)}</b>${p.sub ? `<br>${esc(p.sub)}` : ''}<br>${esc(name(p.user_id))} · ${esc(p.device)}<br>${clock(p.started)} – ${p.how === 'on' ? 'now' : clock(p.ended)}, ${len(p.watched_s)} watched${p.key ? `<br>Started by ${esc(p.key)}` : ''}`)}><rect x="${X}" y="${y}" width="${w}" height="${h}" rx="4" fill="${paint(p)}"/>`
        + (p.key && w > 18 ? `<circle cx="${X + 10}" cy="${y + h / 2}" r="5" fill="#0c0914"/><circle cx="${X + 10}" cy="${y + h / 2}" r="3" fill="#7dff95"/>` : '')
        + (room > 4 ? `<text class="w" x="${X + (p.key ? 20 : 8)}" y="${y + h / 2 + 4}">${esc(said.length > room ? `${said.slice(0, room - 1)}…` : said)}</text>` : '') + '</g>';
    });
  });
  if (now > from && now < to) o += `<line x1="${x(now)}" x2="${x(now)}" y1="${top - 6}" y2="${H}" stroke="#fff" stroke-width="2"/>`;
  return `<svg width="${W}" height="${H}">${o}</svg>`;
}

function spark(W, v, c) {
  const m = Math.max(...v, 1), pts = v.map((y, i) => `${(i / Math.max(1, v.length - 1) * (W - 8) + 4).toFixed(1)},${(36 - y / m * 30).toFixed(1)}`);
  return `<svg width="${W}" height="42"><path d="M${pts.join('L')}V40H4Z" fill="${c}" opacity=".14"/><path d="M${pts.join('L')}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/></svg>`;
}

/** How long each device waits for the picture: the usual, and the slowest one in twenty. */
function starts(W, rows) {
  const L = 150, R = W > 520 ? 150 : 10, max = Math.max(3000, ...rows.map((r) => r.start_slow_ms)), step = [1000, 2000, 5000, 10000, 20000].find((s) => max / s <= 5) || 60000, top = Math.ceil(max / step) * step, H = 26 + rows.length * 42;
  const x = (v) => L + v / top * (W - L - R);
  let o = '';
  for (let v = 0; v <= top; v += step) o += `<line x1="${x(v)}" x2="${x(v)}" y1="18" y2="${H - 8}" stroke="#fff" stroke-opacity=".08"/><text x="${x(v)}" y="11" text-anchor="middle">${v / 1000} s</text>`;
  rows.forEach((r, i) => {
    const y = 44 + i * 42;
    o += `<g ${tip(`<b>${esc(r.device)}</b><br>Usually ${secs(r.start_ms)}<br>One in twenty takes ${secs(r.start_slow_ms)} or more`)}><rect x="0" y="${y - 20}" width="${W}" height="40" fill="#fff" opacity="0"/><text class="s" x="0" y="${y + 4}">${esc(r.device.length > 20 ? `${r.device.slice(0, 19)}…` : r.device)}</text>
      <line x1="${x(r.start_ms)}" x2="${x(r.start_slow_ms)}" y1="${y}" y2="${y}" stroke="#1f60ab" stroke-width="3" stroke-linecap="round"/><circle cx="${x(r.start_ms)}" cy="${y}" r="7" fill="${BLUE}" stroke="#08070c" stroke-width="2"/>${R > 100 ? `<text class="s" x="${W}" y="${y + 4}" text-anchor="end">${secs(r.start_ms)}, at worst ${secs(r.start_slow_ms)}</text>` : ''}</g>`;
  });
  return `<svg width="${W}" height="${H}">${o}</svg>`;
}

/** Different channels on at the same time, through one day, against how many can be. */
function seats(W, d) {
  const L = 26, H = 220, T = 26, B = 24, from = d.tv_a, on = d.tv.filter((p) => p.how !== 'failed'), marks = [...new Set([from, from + 86400, ...on.map((p) => Math.max(from, p.started)), ...on.map((p) => Math.min(from + 86400, p.ended))])].sort((a, b) => a - b);
  const steps = marks.map((t) => [t, new Set(on.filter((p) => p.started <= t && p.ended > t).map((p) => p.channel_id)).size]), top = Math.max(d.seats + 1, 3, ...steps.map((s) => s[1])), y = (v) => T + (top - v) / top * (H - T - B), x = (t) => L + (t - from) / 86400 * (W - L);
  let o = '';
  for (let v = 0; v <= top; v++) o += `<line x1="${L}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="#fff" stroke-opacity=".08"/><text x="${L - 10}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  for (let h = 0; h < 24; h += W > 520 ? 3 : 6) o += `<text x="${x(from + h * HOUR)}" y="${H - 5}">${two(h)}:00</text>`;
  const path = `M${x(from)},${y(0)}${steps.map(([t, v]) => `H${x(t)}V${y(v)}`).join('')}`;
  o += `<path d="${path}V${y(0)}Z" fill="${BLUE}" opacity=".16"/><path d="${path}" fill="none" stroke="${BLUE}" stroke-width="2"/>`;
  if (d.seats) o += `<line x1="${L}" x2="${W}" y1="${y(d.seats)}" y2="${y(d.seats)}" stroke="#f0a35a" stroke-width="1.5" stroke-dasharray="5 5"/><text class="s" x="${L + 6}" y="${y(d.seats) - 8}">As many as can be: ${d.seats}</text>`;
  d.tv.filter((p) => p.failed === 'seats_full').forEach((p) => { o += `<circle class="hit" data-play="${p.id}" cx="${x(p.started)}" cy="${y(d.seats)}" r="6" fill="${BAD}" stroke="#08070c" stroke-width="2" ${tip(`<b>${clock(p.started)}</b><br>${esc(name(p.user_id))} was refused ${esc(p.title)}`)}/>`; });
  return `<svg width="${W}" height="${H}">${o}</svg>`;
}

/** One sitting, from beginning to end: running, paused, standing still. */
function sitting(W, d) {
  const p = d.play, a = p.started, b = Math.max(p.ended, a + 1), x = (t) => (Math.max(a, Math.min(b, t)) - a) / (b - a) * W;
  let o = `<rect width="${W}" height="16" rx="3" fill="${BLUE}"/>`, from = 0;
  d.events.forEach((e) => {
    if (e.what === 'pause') from = e.at;
    if ((e.what === 'resume' || e.what === 'back' || e.what === 'end') && from) { o += `<rect x="${x(from)}" width="${Math.max(2, x(e.at) - x(from))}" height="16" fill="#4a4458" ${tip(`Paused ${len(e.at - from)}`)}/>`; from = 0; }
    if (e.what === 'wait') { const s = Number(e.detail) || 0; o += `<rect x="${x(e.at - s)}" width="${Math.max(3, x(e.at) - x(e.at - s))}" height="16" fill="#f0a35a" ${tip(`The picture stood still for ${s} s`)}/>`; }
  });
  return `<svg width="${W}" height="34">${o}<text x="0" y="31">${clock(a)}</text><text x="${W}" y="31" text-anchor="end">${clock(b)}</text></svg>`;
}

// ---------------------------------------------------------------- the top of every page
function filters(more = '', csv = true) {
  const r = get('from') ? '' : get('range') || '30', day = get('from');
  return html`<div class="ax-bar"><div class="ax-seg">${RANGES.map(([k, n]) => html`<a href="${link({ range: k, from: '', to: '' })}" class="${r === k ? 'on' : ''}">${n}</a>`)}</div>
    ${day ? html`<a class="btn small" href="${link({ from: '', to: '' })}">${longDay(isoT(day))} ✕</a>` : ''}${more}<span class="sp"></span>
    ${csv ? html`<a class="btn small" href="${base()}/export.csv?${timeQuery({ user: mine() ? '' : get('user') })}" download>Export</a>` : ''}</div>`;
}
function tabs() {
  const t = get('key') ? 'assistant' : get('tab');
  const row = mine() ? [['', 'Overview'], ['history', 'History'], ['devices', 'Devices']] : [['', 'Overview'], ['history', 'History'], ['quality', 'How well it plays'], ['assistant', 'Jarvis and API']];
  return html`<nav class="ax-tabs">${row.map(([k, n]) => html`<a href="${fresh({ tab: k })}" class="${t === k ? 'on' : ''}">${n}</a>`)}</nav>`;
}
const since = (d) => (d.a < d.since ? html`<p class="ax-note">LENTA has been keeping this since ${date(d.since, { day: 'numeric', month: 'long', year: 'numeric' })}. What was watched before is not in the hours.</p>` : '');

// ---------------------------------------------------------------- pages
const VIEWS = {
  async overview() {
    const d = await api.get(`${base()}/overview?${timeQuery()}`);
    people(d.users);
    const t = d.totals, on = (id) => d.live.find((p) => p.user_id === id), names = [...new Set(d.today.map((p) => p.device))];
    const tile = (u) => {
      const l = on(u.id), last = u.last;
      return html`<a class="ax-p ax-ut c3" href="${fresh({ user: u.id })}"><div class="hd">${face(u.id)}<div><div class="nm"><span class="ell">${name(u.id)}</span><span class="ax-tag">${who[u.id].admin ? 'Admin' : 'Viewer'}</span></div><div class="mut ax-here">${presence(d.here.users[u.id], l, !!last)}</div></div></div>
        <div class="mid"><div><div class="big">${hrs(u.watched_s)}</div><div class="mut" style="margin-top:6px">${change(u.change)}</div></div><div data-spark="${u.id}"></div></div>
        <div class="ax-fact"><span>${l ? 'Now' : 'Last'}</span><span class="ell">${l ? l.title : last ? last.title : '–'}</span></div><div class="ax-fact"><span>Most</span><span class="ell">${u.most ? `${u.most.title}, ${hrs(u.most.watched_s)}` : '–'}</span></div>
        <div class="ax-fact"><span>Mostly on</span><span class="ell">${u.device || '–'}</span></div><div class="go"><span>Open ${name(u.id)}</span><span>›</span></div></a>`;
    };
    const helper = (k) => html`<a class="ax-p ax-ut c3" href="${fresh({ key: k.id })}"><div class="hd"><div class="ax-av" style="background:${HELP}">${k.name[0]}</div><div><div class="nm"><span class="ell">${k.name}</span><span class="ax-tag">API key</span></div><div class="mut ax-here">${helperHere(d.here.keys[k.id], k.last)}</div></div></div>
        <div class="mid"><div><div class="big">${k.done}</div><div class="mut" style="margin-top:6px">things done</div></div><div data-spark="k${k.id}"></div></div>
        <div class="ax-fact"><span>Worked</span><span>${k.done ? `${pct(k.worked / k.done)} of the time` : '–'}</span></div><div class="ax-fact"><span>Started</span><span class="ell">${k.started_s ? `${hrs(k.started_s)} of watching` : '–'}</span></div>
        <div class="ax-fact"><span>Mostly on</span><span class="ell">${k.device || '–'}</span></div><div class="go"><span>Open ${k.name}</span><span>›</span></div></a>`;
    const kinds = Object.values(d.kinds).reduce((a, b) => a + b, 0), sent = d.devices.filter((x) => Object.keys(x.sent).length);
    const from = Math.max(d.today_a, Math.min(d.today_a + 9 * HOUR, ...d.today.map((p) => Math.floor(Math.max(d.today_a, p.started) / HOUR) * HOUR)));
    drawn = [['days', (W) => stacked(W, isPhone() ? 200 : 270, d.chart, every().map((u) => [String(u.id), u.name, u.color]))], ['heat', (W) => heat(W, d.heat)],
      ['today', (W) => lanes(W, names.map((n) => ({ n, a: d.today.filter((p) => p.device === n) })), from, d.today_a + 86400, (p) => colour(p.user_id), { L: isPhone() ? 92 : 134 })],
      ...d.tiles.map((u) => [`#${u.id}`, () => spark(110, u.spark, colour(u.id))]), ...d.keys.map((k) => [`#k${k.id}`, () => spark(110, k.spark, HELP)])];
    return html`${tabs()}${filters()}${since(d)}
      <div class="ax-g">${panel('c12', html`<i class="ax-on"></i>On now`, '', html`<div class="ax-live" id="ax-live">${liveList(d)}</div>`, longDay(d.now))}</div>
      <div class="ax-g">${kpi('c2', 'Watched', hrs(t.watched_s), change(t.change))}${kpi('c2', 'A day, on average', hrs(t.a_day_s), 'all users together')}${kpi('c2', 'Finished', t.finished, 'films and episodes')}${kpi('c2', 'Busiest hour', t.busiest == null ? '–' : `${two(t.busiest)}:00`, t.busiest == null ? '' : `to ${two((t.busiest + 1) % 24)}:00`)}
        ${kpi('c2', 'Most at once', t.peak ? t.peak.screens : '–', t.peak ? `${t.peak.screens === 1 ? 'screen' : 'screens'}, ${when(t.peak.at)}` : '')}${kpi('c2', 'Converted', t.converted == null ? '–' : html`${Math.round(t.converted * 100)}<small>%</small>`, 'of the hours watched')}</div>
      <div class="ax-g">${d.tiles.map(tile)}${d.keys.filter((k) => !k.gone || k.done).map(helper)}</div>
      <div class="ax-g">${panel('c8', `Hours watched each ${d.chart.step}`, '', html`${ofPeople()}${chart('days', 270)}`)}${panel('c4 wide', 'When you watch', 'Every hour of the week, all users', chart('heat', 220))}</div>
      <div class="ax-g">${panel('c12', 'Today, screen by screen', 'What was on where. A green point means an assistant started it.', d.today.length ? html`${ofPeople()}${chart('today', 120)}` : none('Nothing has been watched today.'))}</div>
      <div class="ax-g">${panel('c3', 'Films and series watched most', '', most(d.titles))}${panel('c3', 'Channels watched most', '', most(d.channels, 8))}
        ${panel('c3', 'Where', 'By user', html`${d.devices.length ? d.devices.slice(0, 7).map((x) => bar(x.device, hrs(x.watched_s), split(x.by, d.devices[0].watched_s), { href: history_({ device: x.device }) })) : none('Nothing in this time.')}
          ${kinds ? html`<h3 class="more" style="margin-bottom:12px">What kind</h3>${Object.entries(d.kinds).map(([k, s]) => bar(KIND[k][0], pct(s / kinds), [[s / kinds * 100, KIND[k][1]]], { href: history_({ kind: k }) }))}` : ''}`)}
        ${panel('c3', 'Worth knowing', '', notes(d.notes))}</div>
      <div class="ax-g">${panel('c7', 'Just happened', '', feedList(d.feed), html`<a href="${history_({})}" style="color:var(--accent)">Everything ›</a>`)}
        ${panel('c5 wide', 'How it was sent to each device', 'The number is the part that had to be converted. The rest costs the server almost nothing.', sent.length ? html`${legend(Object.values(SENT))}${sent.map((x) => { const all = Object.values(x.sent).reduce((a, b) => a + b, 0); return bar(x.device, pct((x.sent.transcode || 0) / all), Object.keys(SENT).map((k) => [(x.sent[k] || 0) / all * 100, SENT[k][1]])); })}` : none('Nothing in this time.'))}</div>`;
  },

  async user() {
    const id = get('user'), d = await api.get(`${mine() ? base() : `${base()}/users/${encodeURIComponent(id)}`}?${timeQuery()}`);
    people(d.users);
    const u = d.user, t = d.totals, all = every(), i = all.findIndex((x) => x.id === u.id), l = d.live[0], tab = get('tab'), them = mine() ? 'you' : u.name, k2 = Object.keys(KIND).filter((k) => d.kinds[k] || d.chart.by.some((x) => x[k]));
    const total = Object.values(d.kinds).reduce((a, b) => a + b, 0), ends = [['Finished', d.ends.finished, '#338ced'], ['Still going', d.ends.going, '#164f94'], ['Left in the first quarter', d.ends.left, '#4a4458']], sum = ends.reduce((n, e) => n + e[1], 0);
    // each evening under the same hours: from 16:00, or earlier if something was on earlier
    const week = d.week_days.slice(0, 7).map((a, n) => ({ a, b: d.week_days[n + 1] })).reverse(), first = Math.min(16, ...d.week.map((p) => new Date(p.started * 1000).getHours()).filter((h) => h >= 6));
    drawn = [['days', (W) => stacked(W, isPhone() ? 200 : 270, d.chart, k2.map((k) => [k, ...KIND[k]]))], ['heat', (W) => heat(W, d.heat)], ['cal', (W) => calendar(W, d.calendar, d.calendar_a)],
      ['week', (W) => { const from = week[0].a + first * HOUR; return lanes(W, week.map((w, n) => { const a = d.week.filter((p) => p.started >= w.a && p.started < w.b); return { n: n ? date(w.a + 43200, { weekday: 'long' }) : 'Today', sub: a.length ? len(a.reduce((s, p) => s + p.watched_s, 0)) : '', a0: w.a + first * HOUR, a }; }), from, week[0].a + 25 * HOUR, (p) => KIND[p.kind][1], { L: isPhone() ? 84 : 124, h: 34 }); }]];
    const head = mine() ? html`${tabs()}` : html`<p class="ax-crumb"><a href="${fresh({})}">Activity</a> › ${u.name}</p><div class="ax-uh">${face(u.id)}<div><h2>${u.name}</h2><div class="mut">${u.admin ? 'Admin' : 'Viewer'} · ${n1(d.all_devices.length, 'device', 'devices')}</div><div class="mut ax-here">${presence(d.here, l, !!d.latest.length)}</div></div>
        ${all.length > 1 ? html`<a class="btn small" href="${link({ user: all[(i + all.length - 1) % all.length].id })}">‹ ${all[(i + all.length - 1) % all.length].name}</a><a class="btn small" href="${link({ user: all[(i + 1) % all.length].id })}">${all[(i + 1) % all.length].name} ›</a>` : ''}</div>
      <nav class="ax-tabs">${[['', 'Overview'], ['history', 'History'], ['devices', 'Devices'], ['did', 'What Jarvis did']].map(([k, n]) => html`<a href="${link({ tab: k, device: '', kind: '', how: '', q: '' })}" class="${tab === k ? 'on' : ''}">${n}</a>`)}</nav>`;
    if (tab === 'devices') {
      return html`${head}${filters('', false)}<div class="ax-g">${panel('c12', 'Devices', html`The name comes from the device itself: Settings › Playback › Media pages › This device › Name.`, d.all_devices.length ? html`<div class="scroll"><table class="ax-t"><thead><tr><th>Device</th><th class="x">What it is</th><th class="r">Watched</th><th class="r">Times</th><th class="x">First seen</th><th>Last seen</th></tr></thead><tbody>
          ${d.all_devices.map((x) => html`<tr><td>${x.device}</td><td class="x mut">${x.model}</td><td class="r">${x.watched_s ? len(x.watched_s) : '–'}</td><td class="r">${x.times || '–'}</td><td class="x">${date(x.first_seen, { day: 'numeric', month: 'short', year: 'numeric' })}</td><td>${when(x.last_seen)}</td></tr>`)}</tbody></table></div>` : none('No device has been seen yet.'))}</div>
        <div class="ax-g">${panel('c12', 'Signing in', '', feedList(d.signins))}</div>${mine() ? '' : html`<div class="ax-g">${panel('c12', 'Delete this history', `Deletes everything ${u.name} watched and did from the activity pages. Where each title was left stays as it is.`, html`<button class="btn small danger" id="ax-forget">Delete ${u.name}'s history</button>`)}</div>`}`;
    }
    if (tab === 'did') return html`${head}${filters('', false)}<div class="ax-g">${panel('c12', `What assistants did for ${u.name}`, '', d.by_assistant.length ? d.by_assistant.map((e) => html`<div class="ax-fd"><time>${when(e.at)}</time>${dot(e.ok ? HELP : BAD)}<span>${did(e)}${e.device && e.what !== 'find' && e.what !== 'guide' ? html`<br><span class="mut">${e.device}</span>` : ''}</span></div>`) : none('Nothing in this time.'))}</div>`;
    return html`${head}${filters()}${mine() ? html`<p class="ax-note">LENTA keeps a history of what is watched with this account. Only you and the administrator can see it, and an assistant the administrator allows to.</p>` : ''}${since(d)}
      <div class="ax-g">${panel('c6', html`${l ? html`<i class="ax-on"></i>` : ''}${l ? 'Watching now' : 'Last watched'}`, '', html`<div id="ax-live" data-big="1">${l ? d.live.map((p) => liveCard(p, true)) : d.latest[0] ? plays(d.latest.slice(0, 2), { showWho: false }) : none('Nothing yet.')}</div>`)}
        <div class="c6 ax-six" style="width:50%">${kpi('', 'Watched', hrs(t.watched_s), change(t.change))}${kpi('', 'Days with LENTA', html`${t.days} <small>of ${d.counted}</small>`, t.days ? `about ${hrs(t.watched_s / t.days)} on those days` : '')}${kpi('', 'Longest day', t.longest ? hrs(t.longest.s) : '–', t.longest ? date(isoT(t.longest.day)) : '')}
          ${kpi('', 'Finished', t.finished, `of ${n1(t.of, 'film or episode', 'films and episodes')}`)}${kpi('', 'Started by Jarvis', t.times ? html`${Math.round(t.by_key / t.times * 100)}<small>%</small>` : '–', t.times ? `${t.by_key} of ${n1(t.times, 'time', 'times')}` : '')}${kpi('', 'Intros skipped', t.intros, t.intros_s ? `saved about ${len(t.intros_s)}` : '')}</div></div>
      <div class="ax-g">${panel('c8', `Hours each ${d.chart.step}`, '', html`${ofKinds(d.kinds)}${chart('days', 270)}`)}${panel('c4 wide', `When ${them} watch${mine() ? '' : 'es'}`, 'Every hour of the week', chart('heat', 220))}</div>
      <div class="ax-g">${panel('c12', 'The last seven days', `Each line is one day, from ${two(first)}:00. A green point means an assistant started it.`, d.week.length ? html`${ofKinds(Object.fromEntries(d.week.map((p) => [p.kind, 1])))}${chart('week', 300)}` : none('Nothing in the last seven days.'))}</div>
      <div class="ax-g">${panel('c3', 'Watched most', 'Films and series', most(d.titles))}
        ${panel('c3', 'Channels', '', html`${most(d.channels, 5)}${d.genres.length ? html`<h3 class="more" style="margin-bottom:12px">Kinds of film and series</h3>${d.genres.slice(0, 5).map((g) => bar(g.name, hrs(g.watched_s), [[g.watched_s / d.genres[0].watched_s * 100, BLUE]]))}` : ''}`)}
        ${panel('c3', `Where ${them} watch${mine() ? '' : 'es'}`, '', html`${d.devices.length ? d.devices.slice(0, 6).map((x) => bar(x.device, hrs(x.watched_s), [[x.watched_s / d.devices[0].watched_s * 100, BLUE]], { href: history_({ device: x.device }) })) : none('Nothing in this time.')}
          ${d.moved.length ? html`<h3 class="more">One film, several screens</h3>${d.moved.map((m) => html`<p class="sub" style="margin:8px 0 0"><b style="color:var(--text)">${m.title}</b>${m.sub ? ` ${m.sub}` : ''}, ${date(m.at)}<br>${m.path.map((x) => `${x.device}, ${len(x.watched_s)}`).join(' → ')}</p>`)}` : ''}
          ${total ? html`<h3 class="more" style="margin-bottom:12px">What kind</h3>${Object.entries(d.kinds).map(([k, s]) => bar(KIND[k][0], pct(s / total), [[s / total * 100, KIND[k][1]]], { href: history_({ kind: k }) }))}` : ''}`)}
        ${panel('c3', 'Finished, or left?', sum ? n1(sum, 'film or episode', 'films and episodes') : '', sum ? html`<div class="ax-split">${ends.filter((e) => e[1]).map(([, n, c]) => html`<i style="width:${n / sum * 100}%;background:${c}"></i>`)}</div>${ends.map(([n, v, c]) => html`<div class="ax-row" style="padding:5px 0"><span style="display:flex;align-items:center">${dot(c)}${n}</span><span>${v}</span></div>`)}
          ${d.ends.left_titles.length ? html`<p class="sub" style="margin:14px 0 6px">Left early, and where</p>${d.ends.left_titles.map((p) => html`<div class="ax-row" style="padding:4px 0"><span class="ell">${p.title} ${p.sub}</span><span class="mut" style="white-space:nowrap">after ${len(p.to_s || 0)}</span></div>`)}` : ''}` : none('Nothing in this time.'))}</div>
      ${d.notes.length ? html`<div class="ax-g">${panel('c12', 'Worth knowing', '', notes(d.notes))}</div>` : ''}
      <div class="ax-g">${panel('c12', 'The last twelve months', `${hrs(d.year_s)} on ${n1(Object.keys(d.calendar).length, 'day', 'days')}. Press a day to see what was on.`, chart('cal', 120))}</div>
      <div class="ax-g">${panel('c12', 'Latest', '', plays(d.latest, { showWho: false }), html`<a href="${history_({})}" style="color:var(--accent)">Whole history ›</a>`)}</div>
      ${d.before ? html`<p class="ax-note">${n1(d.before, 'film or episode', 'films and episodes')} watched before LENTA kept a history ${d.before === 1 ? 'is' : 'are'} not counted: only the place where each was left is known.</p>` : ''}`;
  },

  async history() {
    const ask = (offset) => api.get(`${base()}/history?${timeQuery({ user: mine() ? '' : get('user'), device: get('device'), kind: get('kind'), how: get('how'), q: get('q'), offset })}`);
    const d = await ask(0);
    while (d.plays.length < Math.min(listed, d.total)) { const m = await ask(d.plays.length); if (!m.plays.length) break; d.plays.push(...m.plays); }
    people(d.users);
    const pick = (id, first, rows, value) => html`<select class="input" id="${id}" aria-label="${first}"><option value="">${first}</option>${rows.map(([v, n]) => html`<option value="${v}" ${String(v) === value ? raw('selected') : ''}>${n}</option>`)}</select>`;
    const devices = d.devices.includes(get('device')) || !get('device') ? d.devices : [...d.devices, get('device')];
    drawn = [];
    after = (body) => {
      const go = (k) => (e) => { location.hash = link({ [k]: e.target.value }); };
      for (const [id, k] of [['ax-user', 'user'], ['ax-device', 'device'], ['ax-kind', 'kind'], ['ax-how', 'how'], ['ax-q', 'q']]) { const el = body.querySelector(`#${id}`); if (el) el.onchange = go(k); }
      let have = d.plays.length;
      const more = body.querySelector('#ax-more');
      if (more) more.onclick = async (e) => {
        const btn = e.currentTarget;
        btn.disabled = true;
        try {
          const m = await ask(have);
          listed = have += m.plays.length;
          d.plays.push(...m.plays);
          mount(body.querySelector('#ax-list'), plays(d.plays, { days: d.days }));
          falls(body);
          if (have >= m.total || !m.plays.length) btn.remove();
        } catch (err) { toast(err.message, 'error'); }
        btn.disabled = false;
      };
    };
    return html`${get('user') && !mine() ? html`<p class="ax-crumb"><a href="${fresh({})}">Activity</a> › <a href="${fresh({ user: get('user') })}">${name(Number(get('user')))}</a> › History</p>` : tabs()}
      ${filters(html`${mine() ? '' : pick('ax-user', 'Everyone', every().map((u) => [u.id, u.name]), get('user'))}${pick('ax-device', 'Every device', devices.map((x) => [x, x]), get('device'))}${pick('ax-kind', 'Everything', Object.entries(KIND).map(([k, v]) => [k, v[0]]), get('kind'))}
        ${pick('ax-how', 'However it ended', [['finished', 'Finished'], ['left', 'Left early'], ['failed', 'Did not start'], ['assistant', 'Started by an assistant']], get('how'))}<input class="input" id="ax-q" type="search" placeholder="Find a title or channel" value="${get('q')}" aria-label="Find a title or channel">`)}${since(d)}
      <div class="ax-g">${panel('c8', 'Everything that was watched', `${n1(d.total, 'time', 'times')}, ${hrs(d.watched_s)}. Press a line to see how it went.`, html`<div class="scroll" id="ax-list">${plays(d.plays, { days: d.days })}</div>${d.total > d.plays.length ? html`<p style="margin:16px 0 0"><button class="btn small" id="ax-more">Show more</button></p>` : ''}`)}
        <section class="ax-p c4 wide" id="ax-one" data-keep="1">${none('Press a line, and how it went is shown here: when it was paused, where it stood still, and how it was sent.')}</section></div>`;
  },

  async quality() {
    const d = await api.get(`${base()}/quality?${timeQuery()}`), t = d.totals, timed = d.devices.filter((x) => x.start_ms), whole = Math.max(1, ...d.why.map((w) => w.watched_s));
    people(d.users);
    drawn = [['starts', (W) => starts(W, timed)], ['seats', (W) => seats(W, d)], ['gpu', (W) => heat(W, d.gpu)]];
    return html`${tabs()}${filters('', false)}${since(d)}
      <div class="ax-g">${kpi('c3', 'Time until the picture comes', secs(t.start_ms), 'half of all starts are quicker than this')}${kpi('c3', 'Watched without a stop', t.times > t.failed ? html`${Math.round(t.smooth / (t.times - t.failed) * 100)}<small>%</small>` : '–', 'of films, episodes and channels')}
        ${kpi('c3', 'Did not start', t.failed, `of ${n1(t.times, 'time', 'times')}`)}${kpi('c3', 'Refused, all TV addresses in use', d.refused, 'channels asked for')}</div>
      <div class="ax-g">${panel('c7', 'How each device feels', 'How long until the picture comes: the point is the usual, the line reaches the slowest one in twenty.', timed.length ? chart('starts', 120) : none('Nothing in this time.'))}
        ${panel('c5 wide', 'Why the server had to convert', 'Films and episodes. Channels are converted so that every screen can show them.', d.why.length ? d.why.map((w) => bar(w.why, hrs(w.watched_s), [[w.watched_s / whole * 100, BLUE]])) : none('Nothing had to be converted.'))}</div>
      <div class="ax-g">${panel('c12', 'Device by device', '', d.devices.length ? html`<div class="scroll"><table class="ax-t"><thead><tr><th>Device</th><th class="r">Watched</th><th class="r">Opened</th><th class="r">Did not start</th><th class="r">Stops an hour</th><th class="r x">Stood still</th><th class="r x">Film starts in</th><th class="r x">Channel starts in</th><th class="r">Converted</th></tr></thead><tbody>
        ${d.devices.map((x) => { const all = Object.values(x.sent).reduce((a, b) => a + b, 0), film = [x.starts.direct, x.starts.remux, x.starts.transcode].filter(Boolean); return html`<tr><td>${x.device}</td><td class="r">${len(x.watched_s)}</td><td class="r">${x.times + x.failed}</td><td class="r" style="${x.failed ? 'color:#ff9d8a' : ''}">${x.failed}</td><td class="r">${x.stalls_an_hour}</td><td class="r x">${x.stall_s ? len(x.stall_s) : '–'}</td>
          <td class="r x">${film.length ? secs(Math.min(...film)) : '–'}</td><td class="r x">${secs(x.starts.live)}</td><td class="r">${all ? pct((x.sent.transcode || 0) / all) : '–'}</td></tr>`; })}</tbody></table></div>` : none('Nothing in this time.'))}</div>
      <div class="ax-g">${panel('c7', `Channels on at once, ${get('from') || (get('range') || '30') !== 'day' ? longDay(d.tv_a + 43200) : 'today'}`, 'How many different channels were on at the same time, against how many can be. A red point is somebody who was refused.', d.tv.length ? chart('seats', 220) : none('No channel was on that day.'))}
        ${panel('c5 wide', 'Channels that gave trouble', '', d.channels.length ? html`<table class="ax-t"><thead><tr><th>Channel</th><th class="r">Opened</th><th class="r">Did not start</th><th class="r">Stops an hour</th><th class="r x">Starts in</th></tr></thead><tbody>${d.channels.map((c) => html`<tr><td>${c.title}</td><td class="r">${c.times}</td><td class="r" style="${c.failed ? 'color:#ff9d8a' : ''}">${c.failed}</td><td class="r">${c.stalls_an_hour}</td><td class="r x">${secs(c.start_ms)}</td></tr>`)}</tbody></table>` : none('No channel was watched in this time.'))}</div>
      <div class="ax-g">${panel('c7', 'What did not start', '', d.failures.length ? plays(d.failures) : none('Everything started.'))}${panel('c5 wide', 'When the server converts', 'Hours of converting, each hour of the week: when it works hardest', chart('gpu', 220))}</div>`;
  },

  async assistant() {
    let id = get('key');
    const o = await api.get(`${base()}/overview?${timeQuery()}`);
    people(o.users);
    if (!id) id = o.keys.slice().sort((a, b) => (b.last || 0) - (a.last || 0))[0]?.id;
    if (!id) { drawn = []; return html`${tabs()}<div class="ax-g">${panel('c12', 'No assistants yet', '', html`<p class="none">A key for a program such as Jarvis is made in <a href="#/settings/assistants" style="color:var(--accent)">Settings › Assistants</a>. What it does is shown here.</p>`)}</div>`; }
    const d = await api.get(`${base()}/keys/${encodeURIComponent(id)}?${timeQuery()}`), t = d.totals, k = d.key, top = Math.max(1, ...d.what.map((w) => w.n)), days = Math.max(1, d.counted), why = Object.entries(d.reasons), on = Object.entries(d.devices);
    drawn = [['jobs', (W) => stacked(W, 250, d.chart, [['ok', 'Worked', BLUE], ['bad', 'Did not work', BAD]], { count: true })], ['heat', (W) => heat(W, d.heat, true)]];
    after = (body) => body.querySelectorAll('[data-teach]').forEach((b) => { b.onclick = () => teach(d.not_found[Number(b.dataset.teach)]); });
    return html`${tabs()}<div class="ax-uh"><div class="ax-av" style="background:${HELP}">${k.name[0]}</div><div><h2>${k.name}</h2><div class="mut">API key${k.gone ? ', removed' : ''} · acts for ${name(k.user_id)}${t.last ? ` · last asked ${when(t.last)}` : ''}</div></div>
        ${o.keys.filter((x) => x.id !== k.id).map((x) => html`<a class="btn small" href="${fresh({ key: x.id })}">${x.name}</a>`)}</div>${filters('', false)}${since(d)}
      <div class="ax-g">${kpi('c2', 'Things done', t.done, `about ${Math.round(t.done / days)} a day`)}${kpi('c2', 'Worked', t.done ? html`${Math.round(t.worked / t.done * 100)}<small>%</small>` : '–', d.before?.done && t.done ? change(t.worked / t.done - d.before.worked / d.before.done) : '')}${kpi('c2', 'LENTA answered in', t.answer_ms == null ? '–' : html`${Math.round(t.answer_ms)} <small>ms</small>`, `${t.requests.toLocaleString('en-GB')} requests${t.refused ? `, ${t.refused} refused` : ''}`)}
        ${kpi('c2', 'Channel on screen in', secs(d.channel_start_ms), 'from opening to picture')}${kpi('c2', 'Films and channels started', t.started, `of ${o.tiles.length ? 'all that was watched' : ''}`)}${kpi('c2', 'Watching that followed', hrs(t.started_s), 'counted once, under the user')}</div>
      <div class="ax-g">${panel('c8', `What ${k.name} did each ${d.chart.step}`, '', html`${legend([['Worked', BLUE], ['Did not work', BAD]])}${chart('jobs', 250)}`)}${panel('c4 wide', `When ${k.name} is asked`, 'Every hour of the week', chart('heat', 220))}</div>
      <div class="ax-g">${panel('c3', `What ${k.name} is asked for`, '', d.what.length ? d.what.map((w) => bar(DID[w.what] || w.what, w.n, [[w.ok / top * 100, BLUE], [(w.n - w.ok) / top * 100, BAD]])) : none('Nothing in this time.'))}
        ${panel('c3', 'Why it did not work', '', html`${why.length ? why.map(([r, n]) => bar(reason(r), n, [[n / why[0][1] * 100, BAD]])) : none('Everything worked.')}${on.length ? html`<h3 class="more" style="margin-bottom:12px">On which device</h3>${on.map(([n, v]) => bar(n, v, [[v / on[0][1] * 100, BLUE]]))}` : ''}`)}
        ${panel('c3', 'Asked for and not found', `Give the right title or channel here, and LENTA knows it next time ${k.name} asks.`, d.not_found.length ? d.not_found.slice(0, 10).map((n, i) => html`<div class="ax-row" style="padding:8px 0;align-items:center;border-bottom:1px solid rgba(255,255,255,.06)"><span style="min-width:0">“${n.words}”<br><span class="mut">${n1(n.times, 'time', 'times')} · ${n.taught ? 'taught' : reason(n.reason)}</span></span><button class="btn small" data-teach="${i}">${n.taught ? 'Change' : 'Teach'}</button></div>`) : none('Everything asked for was found.'))}
        ${panel('c3', 'The latest', '', d.latest.length ? d.latest.slice(0, 12).map((e) => html`<div class="ax-fd"><time class="t" style="width:${e.at < day0(d.now) ? 92 : 50}px">${when(e.at)}</time>${dot(e.ok ? BLUE : BAD)}<span>${did(e)}${e.device && e.what !== 'find' && e.what !== 'guide' ? html`<br><span class="mut">${e.device}</span>` : ''}</span></div>`) : none('Nothing in this time.'))}</div>
      <div class="ax-g">${panel('c6', 'What was watched after it', 'Films, series and channels it opened', most([...d.titles, ...d.channels].sort((a, b) => b.watched_s - a.watched_s), 8))}
        ${panel('c6', 'What it calls', 'Every request, counted. Most of them only ask what is playing.', d.paths.length ? html`<div class="scroll"><table class="ax-t"><thead><tr><th>Address</th><th class="r">Times</th><th class="r">Refused</th><th class="r">Answered in</th></tr></thead><tbody>${d.paths.map((p) => html`<tr><td style="word-break:break-all">${p.path}</td><td class="r">${p.n.toLocaleString('en-GB')}</td><td class="r">${p.refused}</td><td class="r">${Math.round(p.ms)} ms</td></tr>`)}</tbody></table></div>` : none('Nothing in this time.'))}</div>`;
  },
};

// ---------------------------------------------------------------- one sitting
const SAID = {
  open: (e) => (e.detail ? `Opened by ${e.detail}` : 'Opened'), back: () => 'Opened again', picture: (e) => (e.detail ? `The picture came after ${secs(Number(e.detail))}` : 'The picture came'), resume: () => 'Went on', programme: (e) => html`On the channel: <b>${e.detail}</b>`,
  pause: (e) => ({ remote: 'Paused by an assistant', device: 'Paused by the device itself', hidden: 'Paused in the background' }[e.detail] || 'Paused'), wait: (e) => `The picture stood still for ${e.detail} s`, intro: (e) => `Skipped the intro${Number(e.detail) ? `, ${len(Number(e.detail))}` : ''}`,
  subtitles: (e) => (e.detail === 'off' ? 'Subtitles off' : `Subtitles: ${e.detail}`), audio: (e) => `Sound track: ${e.detail || 'changed'}`, quality: (e) => `Quality: ${e.detail}`, failed: (e) => `It ${reason(e.detail) === 'did not start' ? 'did not start' : `did not play: ${reason(e.detail)}`}`,
  jump: (e) => { const [a, b] = e.detail.split('>').map(Number); return `Jumped ${b > a ? 'on' : 'back'} ${len(Math.abs(b - a))}, to ${len(b)}`; }, end: (e) => (e.detail === 'finished' ? 'Finished' : 'Closed'),
};
const chosen = (body) => body.querySelectorAll('tr[data-play]').forEach((r) => r.classList.toggle('on', r.dataset.play === String(opened)));
async function one(id, body, again = false) {
  const d = await api.get(`${base()}/plays/${id}`), p = d.play, side = body.querySelector('#ax-one');
  const inside = html`<div class="ax-lc big">${poster(p)}<div class="tx"><b>${p.title}</b><div class="mut">${p.sub}${p.episode ? ` · ${p.episode}` : ''}</div><div class="ax-who">${dot(colour(p.user_id))}${mine() ? '' : `${name(p.user_id)} · `}${p.device}</div><div class="mut" style="margin-top:4px">${longDay(p.started)}</div>${p.key ? html`<div class="ax-who">${dot(HELP)}Started by ${p.key}</div>` : ''}</div></div>
    ${p.how === 'failed' ? '' : html`<div data-chart="one" style="margin:18px 0 6px;min-height:34px"></div>`}
    <div class="ax-fact w"><span>Watched</span><span>${len(p.watched_s)}${p.paused_s > 30 ? `, paused ${len(p.paused_s)}` : ''}</span></div>${p.duration_s ? html`<div class="ax-fact w"><span>From – to</span><span>${len(p.from_s || 0)} – ${len(p.to_s || 0)} of ${len(p.duration_s)}</span></div>` : ''}
    <div class="ax-fact w"><span>How it ended</span><span>${ended(p)}</span></div>${p.mode ? html`<div class="ax-fact w"><span>Sent</span><span>${mode(p.mode)} ${p.quality && p.quality !== 'original' ? p.quality : ''}</span></div>` : ''}${p.why ? html`<div class="ax-fact w"><span>Because</span><span>${p.why}</span></div>` : ''}
    <div class="ax-fact w"><span>Picture came after</span><span>${secs(p.start_ms)}</span></div><div class="ax-fact w"><span>Stood still</span><span>${p.stalls ? `${n1(p.stalls, 'time', 'times')}, ${len(p.stall_ms / 1000)} altogether` : 'never'}</span></div>
    <div class="ax-fact w"><span>Other times</span><span>${d.other_times ? `${d.other_times}, ${len(d.other_s)} altogether` : 'none'}</span></div>
    <h3 class="more" style="margin-bottom:6px">Minute by minute</h3>${d.events.map((e) => html`<div class="ax-fd"><time class="t">${clock(e.at)}</time><span>${SAID[e.what] ? SAID[e.what](e) : e.what}</span></div>`)}
    ${p.item_id || p.channel_id ? html`<p style="margin:14px 0 0"><a class="btn small" href="${p.channel_id ? `#/play/live/${p.channel_id}` : `#/item/${p.show_id || p.item_id}`}">${p.channel_id ? 'Watch the channel' : 'Open the title'}</a></p>` : ''}`;
  let box = side;
  if (again) {
    if (opened !== id || !side || !side.offsetWidth) return;
    const t = document.createElement('div');
    mount(t, inside);
    falls(t);
    renew(side, t, true);
  } else if (side && side.offsetWidth) mount(side, inside);
  else box = modal(html`<div class="ax">${inside}<p style="margin:18px 0 0;text-align:right"><button class="btn" data-close>Close</button></p></div>`).box;
  if (!again) opened = side && side.offsetWidth ? id : null;
  chosen(body);
  drawn = drawn.filter((c) => c[0] !== 'one').concat([['one', (W) => sitting(W, d)]]);
  paint(box);
  if (!again) hints(box);
  falls(box);
}

// ---------------------------------------------------------------- "when he says this, he means that"
function teach(n) {
  const channel = n.kind === 'channel';
  const { box, close } = modal(html`<h2>“${n.words}”</h2><p style="color:var(--muted)">Which ${channel ? 'channel' : 'film or series'} is meant? From now on LENTA answers with it.</p>
    <input class="input" type="search" id="tq" placeholder="${channel ? 'Find the channel' : 'Find the title'}" autofocus><div id="tl" style="max-height:46vh;overflow:auto;margin:12px 0"></div>
    <div class="actions">${n.taught ? html`<button class="btn danger" id="tf">Forget it</button>` : ''}<button class="btn" data-close>Cancel</button></div>`);
  let turn = 0, all = null;
  const save = async (ids) => {
    try { await api.post('/api/admin/activity/teach', { user_id: n.user_id, words: n.words, ...ids }); close(); toast(Object.keys(ids).length ? 'LENTA knows it now' : 'Forgotten'); refreshView(); } catch (err) { toast(err.message, 'error'); }
  };
  const look = async () => {
    const q = box.querySelector('#tq').value.trim(), my = ++turn;
    let rows = [];
    try {
      if (channel) { all = all || (await api.get('/api/livetv/channels')).channels; rows = all.filter((c) => c.name.toLowerCase().includes(q.toLowerCase())).slice(0, 30).map((c) => ({ ids: { channel_id: c.id }, title: c.name, channel_id: c.id })); }
      else if (q) rows = ((await api.get(`/api/search?q=${encodeURIComponent(q)}`)).titles || []).filter((t) => t.kind === 'movie' || t.kind === 'show').slice(0, 30).map((t) => ({ ids: { item_id: t.id }, title: t.title + (t.year ? ` (${t.year})` : ''), poster: t.poster }));
    } catch (err) { toast(err.message, 'error'); }
    if (my !== turn) return;
    mount(box.querySelector('#tl'), html`<div class="ax">${rows.map((r, i) => html`<button type="button" class="btn small" data-i="${i}" style="display:flex;width:100%;height:auto;padding:6px 10px;margin:0 0 6px;justify-content:flex-start;text-align:left">${poster(r, 's')}<span style="margin-left:12px">${r.title}</span></button>`)}</div>`);
    falls(box);
    box.querySelectorAll('[data-i]').forEach((b) => b.addEventListener('click', () => save(rows[Number(b.dataset.i)].ids)));
  };
  let wait = 0;
  box.querySelector('#tq').addEventListener('input', () => { clearTimeout(wait); wait = setTimeout(look, 250); });
  box.querySelector('#tf')?.addEventListener('click', () => save({}));
  if (channel) look();
}

// ---------------------------------------------------------------- drawing and living
let after = null, hint = null, listed = 0, opened = null;             // how many lines of the history are shown, and the one that is open beside them
function paint(root) {
  for (const [id, draw] of drawn) {
    const el = root.querySelector(id[0] === '#' ? `[data-spark="${id.slice(1)}"]` : `[data-chart="${id}"]`);
    if (el && el.offsetWidth + (id[0] === '#' ? 1 : 0)) {
      const now = draw(Math.floor(el.clientWidth));
      if (el.was !== now || !el.firstChild) { el.innerHTML = el.was = now; el.style.minHeight = ''; }
    }
  }
}
const EVERY = 5000, missing = new Set();
const drawing = (e) => (e.getAttribute && (e.getAttribute('data-chart') || e.getAttribute('data-spark') || e.getAttribute('data-keep'))) || '';       // not dataset: a drawing in the page has none before Chrome 55
const picture = (i) => i.getAttribute('data-src') || i.getAttribute('src');
/** The page as it was becomes the page as it is, touching only what is different: what is being read, pointed at or held by the remote stays where it is. */
function renew(old, now, whole = false) {
  if (!whole && drawing(old)) return;            // paint() does those
  const a = [...old.childNodes], b = [...now.childNodes];
  b.forEach((n, i) => {
    const o = a[i];
    if (!o) return old.appendChild(n);
    if (o.nodeType !== n.nodeType || o.nodeName !== n.nodeName) return old.replaceChild(n, o);
    if (n.nodeType !== 1) { if (o.nodeValue !== n.nodeValue) o.nodeValue = n.nodeValue; return; }
    if (n.nodeName === 'IMG') { if (picture(o) !== picture(n)) old.replaceChild(n, o); return; }
    if (drawing(o) !== drawing(n)) return old.replaceChild(n, o);
    if (drawing(o)) return;
    for (const { name: k, value } of [...n.attributes]) if (o.getAttribute(k) !== value) o.setAttribute(k, value);
    for (const { name: k } of [...o.attributes]) if (!n.hasAttribute(k) && k !== 'tabindex') o.removeAttribute(k);
    renew(o, n);
  });
  a.slice(b.length).forEach((o) => old.removeChild(o));
}
function falls(root) {            // a picture that is not there: its initials
  root.querySelectorAll('img[data-fall]').forEach((i) => { const f = () => { missing.add(picture(i)); const box = i.parentNode; if (box) box.textContent = i.dataset.fall; }; if (missing.has(picture(i))) f(); else if (i.complete && !i.naturalWidth && i.src) f(); else i.addEventListener('error', f, { once: true }); });
}
function hideHint() { if (hint) { hint.remove(); hint = null; } }
function hints(root) {
  const show = (e) => {
    const el = e.target.closest?.('[data-tip]');
    if (!el || !root.contains(el)) return hideHint();
    if (!hint) { hint = document.createElement('div'); hint.className = 'ax-tip'; document.body.appendChild(hint); }
    if (hint.said !== el.dataset.tip) hint.innerHTML = hint.said = el.dataset.tip;       // written by this page, with every name escaped twice on the way in
    const w = hint.offsetWidth, h = hint.offsetHeight, x = e.clientX + 16, y = e.clientY + 16;
    hint.style.left = `${Math.max(8, x + w > innerWidth - 8 ? e.clientX - w - 14 : x)}px`;
    hint.style.top = `${Math.max(8, y + h > innerHeight - 8 ? e.clientY - h - 14 : y)}px`;
  };
  root.addEventListener('mousemove', show);
  root.addEventListener('mouseleave', hideHint);
}

export async function renderActivity(body, q, page) {
  clearTimeout(tick);
  hideHint();
  at = { page, q };
  after = null;
  listed = 0;
  opened = null;
  const here = location.hash, tab = get('tab'), view = get('key') || tab === 'assistant' ? 'assistant' : tab === 'history' ? 'history' : tab === 'quality' && !mine() ? 'quality' : mine() || get('user') ? 'user' : 'overview';
  body.classList.add('ax');
  mount(body, html`<div class="spinner" style="margin:60px auto"></div>`);
  let shown;
  try { shown = await VIEWS[view](); } catch (err) { if (location.hash === here) mount(body, html`<div class="ax-g">${panel('c12', 'The activity could not be read', '', none(err.message))}</div>`); return; }
  if (location.hash !== here || !body.isConnected) return;
  been(view);
  mount(body, html`${back()}${shown}`);
  falls(body);
  paint(body);
  hints(body);
  after?.(body);
  body.addEventListener('click', (e) => {
    const day = e.target.closest?.('[data-day]'), play = e.target.closest?.('[data-play]');
    if (day) { hideHint(); location.hash = history_({ from: day.dataset.day, to: day.dataset.day }); } else if (play) { hideHint(); one(play.dataset.play, body).catch((err) => toast(err.message, 'error')); }
  });
  body.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.matches?.('tr[data-play]')) { e.preventDefault(); e.target.click(); } });
  body.addEventListener('click', async (e) => {
    if (!e.target.closest?.('#ax-forget')) return;
    const id = Number(get('user'));
    if (!(await confirmDialog(`Delete ${name(id)}'s history?`, 'Everything this account watched and did is deleted from the activity pages. This cannot be undone.', 'Delete', true))) return;
    try { await api.del(`/api/admin/activity/users/${id}`); toast('Deleted'); refreshView(); } catch (err) { toast(err.message, 'error'); }
  });
  let width = innerWidth, wait = 0;
  const resize = () => { clearTimeout(wait); wait = setTimeout(() => { if (innerWidth !== width) { width = innerWidth; paint(body); } }, 150); };
  const stop = () => { clearTimeout(tick); hideHint(); window.removeEventListener('resize', resize); window.removeEventListener('hashchange', stop); };
  window.addEventListener('resize', resize);
  window.addEventListener('hashchange', stop);
  // Everything on the page comes from one answer, and is brought up to date together: the box at the top saying that Alex
  // watches while his own tile said he never had was the fault of 1.38.1 (Vlad, 28 Dec 2026). Every five seconds; a
  // history that takes long to add up is asked for less often.
  const again = async () => {
    let took = 0;
    if (!body.isConnected) return stop();
    if (!document.hidden) {
      const t0 = Date.now();
      try {
        const next = await VIEWS[view]();
        if (location.hash !== here || !body.isConnected) return;
        const t = document.createElement('div');
        mount(t, html`${back()}${next}`);
        falls(t);
        renew(body, t);
        paint(body);
        falls(body);
        after?.(body);
        chosen(body);
        if (opened) await one(opened, body, true);
      } catch { /* the next look will do */ }
      took = Date.now() - t0;
    }
    if (location.hash === here && body.isConnected) tick = setTimeout(again, Math.max(EVERY, took * 20));
  };
  tick = setTimeout(again, EVERY);
}
