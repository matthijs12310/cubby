// Icons of the servers, for the dashboard and the friends page. The names are also in dashboard/server_settings.py (ICONS).
(() => {
  const DRAW = {
    "": "M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9",
    sword:
      "M20 4l-1 4.500L9.500 18 6 14.500 15.500 5zM4.500 13l6.500 6.500M7.500 16.500L4 20M16 8l-6.500 6.500",
    pick: "M5 5.500c5.500-2.500 11 .5 13.500 3 2.500 2.500 3 6.500 1.500 10-.5-4-2-6.500-4-8.500s-6.500-4-11-4.500M14.500 9.500L4 20",
    tree: "M12 3l5 6h-2.500l4 5H5.500l4-5H7zM12 14v7M9 21h6",
    castle: "M4 21V6h3v3h3V6h4v3h3V6h3v15zM10 21v-4a2 2 0 014 0v4",
    gem: "M7 4h10l4 5.500L12 20.500 3 9.500zM3 9.500h18M9.500 9.500L12 20.500l2.500-11L12 4z",
    flame:
      "M12 3c1 3.500 6 5.500 6 11a6 6 0 01-12 0c0-2 1-3.500 2-4.500.5 1.500 1.200 2 2 2.500 0-3.500.5-6.500 2-9z",
    crown: "M4 18L3 7.500l5 3.500 4-6 4 6 5-3.500L20 18zM5 21h14",
    heart:
      "M12 20.500C5.500 16 3 12.500 3 9a4.500 4.500 0 019-1.500A4.500 4.500 0 0121 9c0 3.500-2.500 7-9 11.500z",
    star: "M12 3l2.700 5.800 6.300.8-4.600 4.300 1.200 6.200L12 17l-5.600 3.100 1.200-6.200L3 9.600l6.300-.8z",
    ghost:
      "M5 21v-10a7 7 0 0114 0v10l-2.500-2-2.250 2-2.250-2-2.250 2-2.250-2zM9.500 10.500v1M14.500 10.500v1",
    peak: "M2.500 20L9 7l4 7 2.500-4 6 10zM7 11l2 1.500 2-1.500",
    rocket:
      "M9 15c0-6 3-10.500 10.500-11.500C18.500 11 14.500 15 9 15zM9 15l-1.500-1.500L4 15l3.500-5H11M9 15l1.500 1.500L9 20l5-3.500V13M5 17l-2 4 4-2",
    flag: "M5 21V4M5 5c5-3 9 3 14 0v9c-5 3-9-3-14 0",
  };
  window.serverIcons = Object.keys(DRAW);
  // `src` is the own picture of a server that has one.
  window.serverIcon = (name, size = 18, src = "") =>
    src
      ? `<img class="own" src="${src}" width="${size}" height="${size}" alt="">`
      : `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${DRAW[name] || DRAW[""]}"/></svg>`;
})();
