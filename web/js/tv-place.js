// Never losing the viewer (1.35.0, televisions).
//
// Leaving a page used to forget everything about it: Back from a film landed at the top of Home, or at the first
// of nineteen hundred films, and you walked back to where you had been. So each page you have been on is
// remembered: what had the ring, how far down it was, how far along its rows were. Coming back puts all of it
// where it was. The browser numbers the pages for us: every step in its history carries a number of ours, so
// a number seen before means "back", and no number means a page nobody has been on.
import { $, lookNow, pageScrollBy, pageScrollTo, pageY, sizesNow } from './ui.js';

const places = new Map();
let here = null, last = 0;        // the step being shown, and the highest number given out
let ring = null;                  // the last thing on the page (not in the menu) that had the ring
let ringTop = 0;
let hint = null;                  // the place to come back to, while its page is being drawn
let turning = 0;                  // when a page change began; 0 when nothing is on its way
let cameBack = false;             // the page drawn last was put back where it was
let trying = 0;                   // the search for the ring's old place, until found or until a key is pressed
let settle = () => {};

const view = () => $('#view');
const text = (el) => (el.textContent || '').trim().slice(0, 60);
const same = (el) => [...view().querySelectorAll(el.tagName)].filter(x => x.getAttribute('href') === el.getAttribute('href') && text(x) === text(el));
const listOf = (card) => card.closest('.track') || card.closest('#grid') || card.parentElement;
const keyOf = (card) => card.dataset.id || card.getAttribute('href');

function describe(el) {
  const d = { id: el.id, tag: el.tagName, href: el.getAttribute('href'), text: text(el), top: el.getBoundingClientRect().top, n: 0 };
  const card = el.closest('.card');
  if (!card) { d.n = Math.max(0, same(el).indexOf(el)); return d; }
  const list = listOf(card), row = card.closest('.row');
  d.card = keyOf(card);
  d.row = row ? row.getAttribute('aria-label') : null;
  d.at = [].indexOf.call(list.children, card) + Number(list.dataset.from || 0);
  d.grid = list.id === 'grid';
  return d;
}

const target = (card) => (card.matches('a, button') ? card : card.querySelector('.frame-link') || card.querySelector('a, button'));

function find(d) {
  if (d.id) { const e = document.getElementById(d.id); if (e && view().contains(e)) return e; }
  if (d.card === undefined) {
    const all = [...view().querySelectorAll(d.tag)].filter(x => x.getAttribute('href') === d.href && text(x) === d.text);
    return all[d.n] || all[0] || null;
  }
  let lists;
  if (d.row != null) {
    lists = [...view().querySelectorAll('.row')].filter(r => r.getAttribute('aria-label') === d.row).map(r => r.querySelector('.track')).filter(Boolean);
    lists.forEach(t => t.lentaRow && t.lentaRow.fill());
  } else if (d.grid) lists = [$('#grid')].filter(Boolean);
  else lists = [...new Set([...view().querySelectorAll('.card')].filter(c => !c.closest('.row')).map(listOf))];
  for (const list of lists) {
    const hit = [...list.children].find(c => c.matches('.card') && keyOf(c) === d.card);
    if (hit) return target(hit);
  }
  // The title itself has gone from there, as one does from "Continue watching" when you have finished it: whatever took its place.
  if ((d.row != null || d.grid) && lists[0]) {
    const kids = [...lists[0].children].filter(c => !c.classList.contains('near-wait'));
    const c = kids[Math.min(kids.length - 1, Math.max(0, d.at - Number(lists[0].dataset.from || 0)))];
    if (c) return target(c);
  }
  return null;
}

function take() {
  if (!view()) return null;
  const p = { y: pageY(), ring: ring && view().contains(ring) ? describe(ring) : null, along: [], at: 0 };
  view().querySelectorAll('.row .track').forEach(t => {
    const left = t.lentaRow && !t.lentaRow.full ? t.lentaRow.left : t.scrollLeft;
    if (left) p.along.push([t.closest('.row').getAttribute('aria-label'), left]);
  });
  const grid = $('#grid');
  if (grid) p.at = p.ring && p.ring.grid ? p.ring.at : Number(grid.dataset.from || 0);
  return p;
}

/** At the start of every change of address: put away the page being left, and see whether this one is known. */
export function turnPage() {
  const step = history.state && history.state.lenta;
  if (step != null && step === here) return;                       // the same page drawn again
  if (here != null) places.set(here, take());
  if (step == null) {
    here = ++last;
    history.replaceState({ ...(history.state || {}), lenta: here }, '');
    hint = null;
  } else {
    here = step;
    last = Math.max(last, step);
    hint = places.get(step) || null;
  }
  if (places.size > 60) places.delete(places.keys().next().value);
}

/** True on the first page LENTA was opened with: there is nothing of ours to go back to. */
export const firstPage = () => !(history.state && history.state.lenta > 1);

/** A redraw of the page being looked at (a title was edited, the television came back on): keep its place. */
export function keepPlace() { hint = take(); }

/** The place this page is about to be put back to, for a page that has to fetch the right part of itself. */
export const placeHint = () => hint;

export const pageTurning = () => turning > 0 && Date.now() - turning < 8000;

let going = null, busyTimer = 0;
/** The press was taken: said on what was pressed at once, and with a turning ring if the page is slow. */
export function pageDrawing() {
  turning = Date.now();
  cameBack = false;
  trying++;
  if (going) going.classList.remove('tv-going');
  going = document.activeElement && document.activeElement !== document.body ? document.activeElement.closest('.card') || document.activeElement : null;
  if (going) going.classList.add('tv-going');
  // From the menu: it closes at once, and the turning ring says that the page is coming.
  document.documentElement.classList.remove('menu-open');
  clearTimeout(busyTimer);
  busyTimer = setTimeout(() => document.documentElement.classList.add('tv-busy'), 150);
}

function arrived() {
  turning = 0;
  clearTimeout(busyTimer);
  document.documentElement.classList.remove('tv-busy');
  if (going) going.classList.remove('tv-going');
  going = null;
}

// One look at whether what had the ring is on the page yet. Runs before the new page is painted, so coming
// back shows the page as it was rather than its top and then a jump.
function putBack(p) {
  sizesNow();
  if (!p.done) { pageScrollTo(p.y); lookNow(); }
  p.along.forEach(x => {
    if (x[2]) return;
    const row = [...view().querySelectorAll('.row')].find(r => r.getAttribute('aria-label') === x[0]);
    const t = row && row.querySelector('.track');
    if (!t) return;
    x[2] = true;
    if (t.lentaRow && !t.lentaRow.full) t.lentaRow.left = x[1]; else t.scrollLeft = x[1];
  });
  const el = p.ring && find(p.ring);
  if (!el) return false;
  if (document.activeElement !== el) el.focus({ preventScroll: true });
  const off = el.getBoundingClientRect().top - p.ring.top;         // a row may have come or gone above it
  if (Math.abs(off) > 2) { pageScrollBy(off); lookNow(); }
  return true;
}

/** The page has been drawn. True when it was put back where it was, so that nobody scrolls it to the top.
 *  Called when the new page takes the old one's place, and again when everything about it has arrived. */
export function pageDrawn() {
  arrived();
  const p = hint;
  if (!p) return cameBack;
  hint = null;
  cameBack = true;
  const mine = ++trying, began = Date.now();
  p.along.forEach(x => { x.length = 2; });
  p.done = false;
  let found = 0;
  const again = () => {
    if (mine !== trying) return;
    if (putBack(p)) { found = found || Date.now(); p.done = true; }
    // Parts of a page can arrive after the page: hold the place for a moment, and look for it for a while.
    if (found ? Date.now() - found < 700 : Date.now() - began < 4000) setTimeout(again, 120);
    else if (!found) settle();
  };
  again();
  return true;
}

/** A key was pressed: the viewer has taken over, stop putting things back. */
export function letGo() { trying++; }

/** On the same page with another filter or order: the ring stays on the control that was used. */
export function backToControl() {
  const e = ring && ring.id && document.getElementById(ring.id);
  if (e && view().contains(e)) { e.focus({ preventScroll: true }); return true; }
  return false;
}

export function watchPlace(settleFn) {
  settle = settleFn;
  document.addEventListener('focusin', (e) => {
    const el = e.target;
    if (view() && view().contains(el) && el !== view() && !el.matches('.page')) ring = el;
  });
  // The new page has replaced the old one, before it is painted.
  new MutationObserver(() => { if (turning) pageDrawn(); })
    .observe(view(), { childList: true });
}
