'use strict';
/* Icones SVG no mesmo traco dos desenhos QPainter de app/ui/icons.py (grade
   24x24, traco 1,7, pontas arredondadas). A cor vem de `currentColor`, entao o
   tema troca junto com as variaveis CSS, sem redesenhar nada em Python. */
const ICON_PATHS = {
  dashboard: '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
  import: '<path d="M12 3.5V14"/><path d="M8 10.5l4 4 4-4"/><path d="M4 16v4h16v-4"/>',
  link: '<circle cx="8.75" cy="12.75" r="5.25"/><circle cx="15.25" cy="12.75" r="5.25"/>',
  history: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  settings: '<path d="M4 6.5h16M4 12h16M4 17.5h16"/><circle cx="9" cy="6.5" r="2.2" fill="currentColor" stroke="none"/><circle cx="15" cy="12" r="2.2" fill="currentColor" stroke="none"/><circle cx="8" cy="17.5" r="2.2" fill="currentColor" stroke="none"/>',
  refresh: '<path d="M17.7 17.7A8 8 0 1 1 18.9 8"/><path d="M17.5 3.5l.7 4.9-4.8-.9"/>',
  logout: '<path d="M10 4H5v16h5"/><path d="M9 12h11"/><path d="M16 8l4 4-4 4"/>',
  download: '<path d="M12 3.5V15"/><path d="M7.5 10.5L12 15l4.5-4.5"/><path d="M4.5 20h15"/>',
  folder: '<path d="M3 6.5h6l2.5 2.5H21V19H3Z"/>',
  file: '<path d="M6 3.5h8l4.5 4.5v12.5H6Z"/><path d="M14 3.5V8h4.5"/>',
  check: '<path d="M5 12.5l5 5L19 7"/>',
  alert: '<path d="M12 3.5L21.5 20h-19Z"/><path d="M12 9v5"/><circle cx="12" cy="17.1" r="1" fill="currentColor" stroke="none"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v6"/><circle cx="12" cy="7.65" r="1" fill="currentColor" stroke="none"/>',
  search: '<circle cx="10" cy="10" r="6"/><path d="M15 15l5 5"/>',
  eye: '<path d="M2.5 12C6 6.5 18 6.5 21.5 12 18 17.5 6 17.5 2.5 12Z"/><circle cx="12" cy="12" r="3"/>',
  eye_off: '<path d="M2.5 12C6 6.5 18 6.5 21.5 12 18 17.5 6 17.5 2.5 12Z"/><circle cx="12" cy="12" r="3"/><path d="M4 20L20 4"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M18.6 12h2.6M2.8 12h2.6M16.7 16.7l1.8 1.8M5.5 5.5l1.8 1.8M16.7 7.3l1.8-1.8M5.5 18.5l1.8-1.8M12 18.6v2.6M12 2.8v2.6"/>',
  moon: '<path d="M20 13.8A8.5 8.5 0 1 1 10.2 4a6.8 6.8 0 0 0 9.8 9.8Z"/>',
  server: '<rect x="3.5" y="4.5" width="17" height="6.5" rx="2"/><rect x="3.5" y="13" width="17" height="6.5" rx="2"/><circle cx="7.8" cy="7.75" r="1" fill="currentColor" stroke="none"/><circle cx="7.8" cy="16.25" r="1" fill="currentColor" stroke="none"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9.5C7.5 20 4 17 4 12V6Z"/>',
  external: '<path d="M13 4h7v7"/><path d="M20 4L11 13"/><path d="M18 14v6H4V6h6"/>',
  chevron_right: '<path d="M9 6l6 6-6 6"/>',
  chevron_down: '<path d="M6 9l6 6 6-6"/>',
  trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l.8 13h10.4L18 7"/>',
  database: '<ellipse cx="12" cy="6.25" rx="8" ry="2.75"/><path d="M4 6.25v11.5c0 1.5 3.6 2.75 8 2.75s8-1.25 8-2.75V6.25"/><path d="M4 12c0 1.5 3.6 2.75 8 2.75s8-1.25 8-2.75"/>',
};

function icon(name, size = 18) {
  const paths = ICON_PATHS[name] || '<circle cx="12" cy="12" r="3"/>';
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
}

/* Preenche todos os elementos com [data-icon] (e o tamanho em data-icon-size). */
function paintIcons(root = document) {
  root.querySelectorAll('[data-icon]').forEach((el) => {
    el.innerHTML = icon(el.dataset.icon, Number(el.dataset.iconSize || 18));
  });
}
