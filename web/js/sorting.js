// Tiles put in another order by dragging them: the films of a themed section (1.34.0), the channels of a row on Home (1.38.2).
// They keep their places in the page and only slide, so nothing is redrawn while one is held. A mouse drags at once; a
// finger holds for a moment first, because the same movement scrolls the dialog.
const EDGE = 60;

/** `put(from, at)` is told where the tile went, also when that is where it was. `on` is true while one is held. */
export function sorting(root, { grid, tile, grab, begin: began = () => {}, put }) {
  const press = window.PointerEvent ? 'pointerdown' : 'mousedown', moves = window.PointerEvent ? 'pointermove' : 'mousemove';
  const ends = window.PointerEvent ? ['pointerup', 'pointercancel'] : ['mouseup'];
  const me = { on: false, ended: () => { const was = dragged; dragged = false; return was; } };        // the click that ends a drag is not a click
  let dragged = false;
  root.addEventListener(press, (e) => {
    const held = e.target.closest(grab);
    dragged = false;
    if (!held || me.on || e.button > 0) return;
    const finger = e.pointerType === 'touch', box = held.closest(grid), tiles = [...box.querySelectorAll(tile)];
    if (tiles.length < 2) return;
    const from = tiles.indexOf(held.closest(tile)), x0 = e.clientX, y0 = e.clientY;
    let slots = null, at = from, hold = 0, roll = 0, last = e, scroller = null;
    const where = () => box.getBoundingClientRect();            // asked each time: the dialog may scroll meanwhile
    let g0 = where();
    const begin = () => {
      g0 = where();
      slots = tiles.map(f => { const r = f.getBoundingClientRect(); return { x: r.left - g0.left, y: r.top - g0.top, w: r.width, h: r.height }; });
      me.on = true;
      began();
      tiles[from].classList.add('dragging'); box.classList.add('sorting');
      for (scroller = box; scroller && !(scroller.scrollHeight > scroller.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(scroller).overflowY)); scroller = scroller.parentElement);
      // held against the top or the bottom of what is seen: the rest comes by itself
      roll = scroller ? setInterval(() => {
        const r = scroller.getBoundingClientRect(), top = Math.max(0, r.top), end = Math.min(innerHeight, r.bottom), was = scroller.scrollTop;
        const by = last.clientY < top + EDGE ? -9 : last.clientY > end - EDGE ? 9 : 0;
        if (by) { scroller.scrollTop += by; if (scroller.scrollTop !== was) slide(last); }
      }, 16) : 0;
      if (finger) navigator.vibrate?.(12);
    };
    const slide = (ev) => {
      const g = where(), dx = ev.clientX - x0 - (g.left - g0.left), dy = ev.clientY - y0 - (g.top - g0.top);
      const cx = ev.clientX - g.left, cy = ev.clientY - g.top;
      let best = Infinity;
      slots.forEach((s, n) => { const d = Math.hypot(cx - s.x - s.w / 2, cy - s.y - s.h / 2); if (d < best) { best = d; at = n; } });
      tiles.forEach((f, n) => {
        if (n === from) { f.style.transform = `translate(${dx}px, ${dy}px) scale(1.06)`; return; }
        const to = slots[n > from && n <= at ? n - 1 : n < from && n >= at ? n + 1 : n];
        f.style.transform = to === slots[n] ? '' : `translate(${to.x - slots[n].x}px, ${to.y - slots[n].y}px)`;
      });
    };
    const onMove = (ev) => {
      const far = Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0);
      last = ev;
      if (!slots) {
        if (finger) { if (far > 10) stop(); return; }           // it moved before the hold: that is a scroll
        if (far < 6) return;
        begin();
      }
      slide(ev);
    };
    const still = (ev) => { if (slots) ev.preventDefault(); };  // held: the finger moves the tile and not the dialog
    const stop = (ev) => {
      clearTimeout(hold);
      clearInterval(roll);
      window.removeEventListener(moves, onMove); window.removeEventListener('touchmove', still);
      ends.forEach(n => window.removeEventListener(n, stop));
      if (!slots) return;
      me.on = false; dragged = true;
      setTimeout(() => { dragged = false; }, 60);
      put(from, ev && ev.type !== 'pointercancel' ? at : from);
    };
    if (finger) hold = setTimeout(begin, 280);
    window.addEventListener(moves, onMove); window.addEventListener('touchmove', still, { passive: false });
    ends.forEach(n => window.addEventListener(n, stop));
  });
  root.addEventListener('contextmenu', (e) => { if (me.on) e.preventDefault(); });
  return me;
}
