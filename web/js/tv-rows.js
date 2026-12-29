// A television draws what is near the screen and lets go of what is not (1.35.0).
//
// Home used to be drawn whole, twelve rows and two hundred pictures of it, and a library kept every title you
// had ever scrolled past. Neither matters to a computer. On a television each press of an arrow asks the
// engine where things are, so the more there was, the longer the ring took to move: a tenth of a second at the
// top of a big library and nearly two at the bottom of it. Now both keep about the same few hundred things on
// the page however far down you are, and the space the rest would take is kept, so nothing jumps.
import { lazyHtml, lookNow, onLook, sizesNow } from './ui.js';
import { onCleanup } from './extras.js';

const FIRST = 30;            // titles drawn to measure a library's lines with
const text = (list) => lazyHtml(list.map(x => x.s).join(''));

/** Rows of Home. Each is drawn with its first title only, which is enough to give it its height; the rest
 *  come when it is within a screen and a half and go again when it is four away.
 *  `rest` is one function per row, giving the cards after the first. */
export function nearRows(sections, rest) {
  const rows = sections.map((el, i) => {
    const track = el.querySelector('.track');
    const row = { el, track, full: false, left: 0 };
    row.fill = () => {
      if (row.full) return;
      row.full = true;
      track.insertAdjacentHTML('beforeend', text(rest[i]()));
      if (row.left) track.scrollLeft = row.left;
    };
    row.empty = () => {
      if (!row.full || track.contains(document.activeElement)) return;
      row.left = track.scrollLeft;
      while (track.children.length > 1) track.removeChild(track.lastChild);
      row.full = false;
    };
    track.lentaRow = row;                       // so that coming back to the page can ask for this row by name
    return row;
  });
  const look = () => {
    const H = window.innerHeight;
    const at = rows.map(r => r.el.getBoundingClientRect());          // every question first, every change after
    rows.forEach((r, i) => {
      if (at[i].top < H * 2.5 && at[i].bottom > -H * 1.5) r.fill();
      else if (at[i].top > H * 5 || at[i].bottom < -H * 4) r.empty();
    });
  };
  onCleanup(onLook(look));
  sizesNow();
  look();
}

/** A library's pictures. `items` are the ones already fetched, starting at number `base` of `total`; `start` is
 *  the one to have on screen; `page(offset)` fetches sixty more and `draw(items)` turns titles into cards. */
export function nearGrid({ grid, total, base, items, start = 0, page, draw, size = 60, fit = () => {} }) {
  const have = [], asked = new Set();
  const keep = (from, list) => list.forEach((x, i) => { have[from + i] = x; });
  keep(base, items);
  const above = document.createElement('div'), below = document.createElement('div');
  grid.parentNode.insertBefore(above, grid);
  grid.parentNode.insertBefore(below, grid.nextSibling);
  let cols = 1, high = 1, lines = 1, a = 0, b = 0, waiting = '', gone = false;

  // A title that has not arrived yet: a card of the same size with nothing on it.
  const card = (i) => (have[i] ? text(draw([have[i]])) : waiting);
  const cards = (from, to) => {
    let out = '';
    for (let i = from; i < Math.min(to, total); i++) out += card(i);
    return out;
  };

  // How many fit in a line and how high a line is, asked of the page itself: every theme, every size of
  // picture and the engines without a grid all lay this out their own way.
  function measure() {
    fit();
    grid.innerHTML = text(draw(items.slice(0, FIRST)));
    sizesNow();
    const kids = grid.children;
    if (!kids.length) return;
    const first = kids[0].getBoundingClientRect();
    cols = 1;
    while (cols < kids.length && Math.abs(kids[cols].getBoundingClientRect().top - first.top) < 2) cols++;
    high = cols < kids.length ? kids[cols].getBoundingClientRect().top - first.top : first.height + 22;
    lines = Math.ceil(total / cols);
    grid.dataset.cols = cols;
    const c = kids[0].cloneNode(true);
    c.removeAttribute('data-id');
    c.className = `${c.className.replace(/ has-(logo|art)/g, '')} near-wait`;
    c.innerHTML = '<div class="frame"></div><div class="caption"><span class="t">&nbsp;</span><div class="s">&nbsp;</div></div>';
    waiting = c.outerHTML;
  }

  function fetchNear(from, to) {
    for (let p = Math.floor(from / size) * size; p < Math.min(to, total); p += size) {
      if (asked.has(p)) continue;
      let missing = false;
      for (let i = p; i < Math.min(p + size, total); i++) if (!have[i]) { missing = true; break; }
      if (!missing) { asked.add(p); continue; }
      asked.add(p);
      page(p).then(list => {
        if (gone) return;
        keep(p, list);
        for (let i = Math.max(p, a * cols); i < Math.min(p + list.length, b * cols); i++) {
          const el = grid.children[i - a * cols];
          if (el && el.classList.contains('near-wait')) el.outerHTML = card(i);
        }
        lookNow();
      }, () => { asked.delete(p); });              // asked again at the next look
    }
  }

  function show(from, to) {
    if (from === a && to === b) return;
    if (from >= b || to <= a || b === a) grid.innerHTML = cards(from * cols, to * cols);
    else {
      for (let i = a; i < from; i++) for (let c = 0; c < cols && grid.firstChild; c++) grid.removeChild(grid.firstChild);
      const extra = Math.min(b * cols, total) - Math.min(to * cols, total);
      for (let i = 0; i < extra; i++) grid.removeChild(grid.lastChild);
      if (from < a) grid.insertAdjacentHTML('afterbegin', cards(from * cols, a * cols));
      if (to > b) grid.insertAdjacentHTML('beforeend', cards(b * cols, to * cols));
    }
    sizesNow();
    a = from; b = to;
    grid.dataset.from = a * cols;
    above.style.height = `${a * high}px`;
    below.style.height = `${Math.max(0, lines - b) * high}px`;
  }

  // Three screens' worth is kept, in whole lines: the one you see, one above it and one below. It is only moved
  // when less than half a screen of it is left on either side, so most presses change nothing at all.
  function look() {
    if (gone || !grid.isConnected) return;
    const H = window.innerHeight, top = -above.getBoundingClientRect().top;
    const line = top / high, seen = Math.ceil(H / high) + 1;
    const from = Math.max(0, Math.floor(line - seen)), to = Math.min(lines, Math.ceil(line + seen * 2));
    const short = (a > 0 && line - a < seen / 2) || (b < lines && b - (line + seen) < seen / 2);
    if (b === a || short) show(Math.min(from, Math.max(0, lines - 1)), Math.max(to, 1));
    fetchNear(a * cols, (b + seen * 2) * cols);
  }

  // First what fills the screen, so that it is there soon; what is around it a moment later.
  let soon = 0;
  function lay(first) {
    a = b = 0;
    measure();
    const line = Math.floor(first / cols), seen = Math.ceil(window.innerHeight / high) + 1;
    if (!base && !line) b = Math.min(lines, Math.ceil(grid.children.length / cols));       // what was measured is what is shown
    if (b && b < lines) for (let extra = grid.children.length % cols; extra > 0; extra--) grid.removeChild(grid.lastChild);
    if (b && b < lines && grid.children.length < b * cols) b--;
    show(line ? Math.max(0, line - seen) : 0, Math.min(lines, line + seen));
    clearTimeout(soon);
    soon = setTimeout(look, 400);
  }
  lay(start);
  fetchNear(a * cols, b * cols);
  const off = onLook(look);
  onCleanup(() => { gone = true; off(); clearTimeout(soon); });
  return { again: () => { lay(a * cols); look(); } };       // the pictures changed size
}
