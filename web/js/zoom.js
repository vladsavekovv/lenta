// The picture sizes behind the zoom slider, per card shape (one column's smallest width in px).
// Shared by the pages that draw grids (views.js) and the preview pop-up (hovercard.js), which sizes
// itself over a poster as it would over the same grid drawn wide (1.31.2).
export const ZOOM = {
  poster: [96, 116, 138, 160, 188, 222, 262],
  landscape: [168, 204, 240, 282, 332, 392, 462],
  square: [108, 128, 150, 174, 200, 232, 272],
};
