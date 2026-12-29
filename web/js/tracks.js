// What a film is made of: its picture and its soundtracks, and which of them is played (1.39.0).
// The two small buttons beside Subtitles on a title's page, and the rule the player follows.
import { ensureLanguages, langName } from './subtitles.js';
import { channels, fmtBytes, html, icon, modal, mount } from './ui.js';

export const sameLang = (a, b) => !!a && !!b && (a === b || a.split('-')[0] === b.split('-')[0]);

const VIDEO = { h264: 'H.264', hevc: 'HEVC', av1: 'AV1', vp9: 'VP9', vp8: 'VP8', vc1: 'VC-1', mpeg2video: 'MPEG-2', mpeg4: 'MPEG-4', msmpeg4v3: 'DivX 3', wmv3: 'WMV' };
const AUDIO = { ac3: 'AC3', eac3: 'E-AC3', dts: 'DTS', truehd: 'TrueHD', aac: 'AAC', mp3: 'MP3', mp2: 'MP2', flac: 'FLAC', opus: 'Opus', vorbis: 'Vorbis' };
const named = (list, codec) => list[codec] || (/^pcm/.test(codec || '') ? 'PCM' : (codec || '').toUpperCase());

/** "1080p (HEVC Main)" */
export function videoName(f) {
  const how = [named(VIDEO, f.video_codec), f.profile].filter(Boolean).join(' ');
  return [f.resolution, how ? `(${how})` : ''].filter(Boolean).join(' ') || 'Unknown';
}
/** "English (AAC 5.1)" */
export function audioName(a) {
  const how = [named(AUDIO, a.codec), channels(a.channels)].filter(Boolean).join(' ');
  const l = a.lang || a.language;
  return `${!l || l === 'und' ? 'Unknown language' : langName(l)}${how ? ` (${how})` : ''}`;
}

/** The soundtrack somebody picked, in this file: the same one where it is there, else the nearest to it. An episode can
 *  keep the same soundtrack in another place than the one before, and another version of a film can have it differently. */
export function pickedAudio(file, picked) {
  const all = file?.audio || [];
  if (!picked || !all.length) return null;
  const same = (a) => (a.lang || 'und') === (picked.lang || 'und');
  const title = (a) => (a.title || '') === (picked.title || '');
  return all.find(a => a.index === picked.index && same(a) && a.codec === picked.codec)
    || all.find(a => same(a) && title(a) && a.codec === picked.codec)
    || all.find(a => same(a) && title(a))
    || (picked.lang && picked.lang !== 'und' ? all.find(same) : null) || null;
}
/** The soundtrack a film starts with: the one picked for it, the language from Settings, or the file's first. */
export function startAudio(file, picked, prefs = {}) {
  const all = file?.audio || [];
  return pickedAudio(file, picked)
    || (prefs.auto_tracks !== '0' && prefs.audio_lang && all.find(a => sameLang(a.lang, prefs.audio_lang))) || all[0] || null;
}

const row = (on, id, name, small) => html`<button type="button" class="tk${on ? ' on' : ''}" data-pick="${id}" aria-pressed="${on ? 'true' : 'false'}">
  <span class="tk-mark">${on ? icon('check') : ''}</span><span class="tk-name">${name}${small ? html`<small>${small}</small>` : ''}</span></button>`;
const fact = (k, v) => (v ? html`<div class="tk-fact"><span>${k}</span><b>${v}</b></div>` : '');
const megabits = (n) => (n ? `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} Mbit/s` : '');
const frames = (n) => (n ? `${Number(n.toFixed(3))} a second` : '');

/** Video: what the picture is; with a film kept in more than one version, which of them to play. pick(id) saves it. */
export function openVideoDialog({ title = '', files, file, pick }) {
  let now = file, m = null;
  const draw = () => {
    mount(m.box.querySelector('.tk-body'), html`
      ${files.length > 1 ? html`<div class="tk-list">${files.map(f => row(f.id === now.id, f.id, videoName(f), [f.hdr ? 'HDR' : '', fmtBytes(f.size)].filter(Boolean).join(' · ')))}</div>`
        : html`<p class="tk-one">${videoName(now)}</p>`}
      <div class="tk-facts">
        ${fact('Picture', now.width && now.height ? `${now.width} × ${now.height}` : '')}
        ${fact('Colours', now.hdr ? 'HDR' : 'SDR')}
        ${fact('Frames', frames(now.fps))}
        ${fact('Bitrate', megabits(now.bitrate))}
        ${fact('File', [(now.container || '').toUpperCase(), fmtBytes(now.size)].filter(Boolean).join(' · '))}
        ${fact('Name', now.filename)}
      </div>`);
  };
  m = modal(html`<h2>Video</h2>${title ? html`<p class="tk-title">${title}</p>` : ''}<div class="tk-body"></div>
    <div class="foot"><button class="btn" data-close>Done</button></div>`);
  draw();
  m.box.querySelector('.tk-body').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-pick]');
    const f = b && files.find(x => String(x.id) === b.dataset.pick);
    if (!f || f.id === now.id) return;
    if (await pick(f) === false) return;
    now = f;
    draw();
    m.box.querySelector('.tk.on')?.focus();
  });
  return m;
}

/** Audio: the soundtracks, with a tick at the one that is played. pick(track or null) saves it; null is "as in Settings". */
export async function openAudioDialog({ title = '', file, picked, prefs, forShow = false, pick }) {
  await ensureLanguages();
  const all = file.audio || [];
  let mine = picked;
  const m = modal(html`<h2>Audio</h2>${title ? html`<p class="tk-title">${title}</p>` : ''}<div class="tk-body"></div>
    <div class="foot"><button class="btn" data-close>Done</button></div>`);
  const draw = () => {
    const on = startAudio(file, mine, prefs);
    const byHand = !!pickedAudio(file, mine);
    mount(m.box.querySelector('.tk-body'), !all.length ? html`<p class="tk-one">This file has no sound.</p>`
      : all.length === 1 ? html`<p class="tk-one">${audioName(all[0])}${all[0].title ? html`<small>${all[0].title}</small>` : ''}</p>`
        : html`<div class="tk-list">${all.map(a => row(a === on, a.index, audioName(a), a.title))}</div>
          <p class="tk-note">${byHand ? html`Remembered for this ${forShow ? 'show' : 'film'}. <button type="button" class="tk-auto" data-pick="auto">Choose automatically again</button>`
    : `Chosen automatically. Pick another and LENTA remembers it for this ${forShow ? 'show' : 'film'}.`}</p>`);
  };
  draw();
  m.box.querySelector('.tk-body').addEventListener('click', async (e) => {
    const b = e.target.closest('[data-pick]');
    if (!b) return;
    const a = b.dataset.pick === 'auto' ? null : all.find(x => String(x.index) === b.dataset.pick);
    if (a === undefined) return;
    const saved = await pick(a);
    if (saved === false) return;
    mine = saved;
    draw();
    m.box.querySelector('.tk.on')?.focus();
  });
  return m;
}
