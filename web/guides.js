/* Help: the guides of guides.md in a panel at the side (computer) or from below (phone). First the ones for the open page. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const root = document.documentElement;
  const panel = $("#help"), box = $("#helpIn"), veil = $("#helpVeil");
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), phone = matchMedia("(max-width:760px)");
  const EASE = "cubic-bezier(.2,.8,.2,1)";
  const KEEP = "cubbyHelp"; // so a refresh keeps the panel
  let guides = null, loading = null, open = false, title = "", from = null;

  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const text = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  const icon = (n, size) => `<svg class="i" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-${n}"/></svg>`;

  // "## Title", then "<!-- page icon -->", then blocks: 1. steps, - points, > a tip, or plain words.
  function read(md) {
    return md.split(/^## /m).slice(1).map((part) => {
      const [name, ...rest] = part.split("\n");
      const [, page, sign] = part.match(/<!-- (\S+) (\S+) -->/);
      const blocks = rest.join("\n").replace(/<!--.*?-->/g, "").trim().split(/\n\s*\n/);
      const html = blocks.map((b) => {
        const lines = b.trim().split("\n");
        const items = (sign2) => lines.map((l) => `<li>${text(l.replace(sign2, ""))}</li>`).join("");
        if (/^\d+\. /.test(b)) return `<ol class="gst">${items(/^\d+\. /)}</ol>`;
        if (/^- /.test(b)) return `<ul class="gfa">${items(/^- /)}</ul>`;
        if (/^> /.test(b)) return `<p class="gno">${text(lines.map((l) => l.replace(/^> ?/, "")).join(" "))}</p>`;
        return `<p>${text(lines.join(" "))}</p>`;
      }).join("");
      return { name: name.trim(), page, sign, html };
    });
  }
  const load = () => (loading ||= fetch(panel.dataset.src).then((r) => {
    if (!r.ok) throw new Error(r.status);
    return r.text();
  }).then((md) => { guides = read(md.replace(/\r/g, "")); }).catch(() => { loading = null; }));

  const page = () => {
    const view = document.body.dataset.view || "home";
    return view === "minecraft" ? $("#mcTabs [aria-selected=true]")?.dataset.tab || "console" : view;
  };
  const list = (gs) => `<div class="gl">${gs.map((g) => `<button type="button" data-guide="${esc(g.name)}">${icon(g.sign, 19)}<span>${esc(g.name)}</span><i class="chev"></i></button>`).join("")}</div>`;
  const close = `<button type="button" class="btn sm sq" data-help-x title="Close" aria-label="Close">${icon("x", 16)}</button>`;

  let shown = "";
  function html() {
    if (!guides) return `<div class="gt"><h2>Help</h2>${close}</div><p class="dim">${loading ? "" : "The guides did not load. Close and try again."}</p>`;
    const g = guides.find((x) => x.name === title);
    if (g) return `<div class="gt"><button type="button" class="btn sm sq" data-help-back title="Back" aria-label="Back"><i class="chev b"></i></button><h2>${esc(g.name)}</h2>${close}</div><div class="gd">${g.html}</div>`;
    const here = page();
    return `<div class="gt"><h2>Help</h2>${close}</div>${list(guides.filter((x) => x.page === here))}<p class="dim small gm">More</p>${list(guides.filter((x) => x.page !== here))}`;
  }
  // way: 1 the new part comes from the right, -1 from the left, 0 it fades.
  function draw(way = null) {
    const next = html();
    if (next === shown) return;
    shown = next;
    const old = box.firstElementChild;
    const top = panel.scrollTop;
    const now = document.createElement("div");
    now.innerHTML = next;
    box.querySelectorAll(".ghost").forEach((x) => x.remove());
    box.append(now);
    panel.scrollTop = 0;
    if (!old) return;
    if (way === null || calm.matches || !open) return void old.remove();
    old.classList.add("ghost");
    old.inert = true;
    old.style.top = `${-top}px`;
    old.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${way * -30}px)` }], { duration: 180, easing: "ease", fill: "forwards" }).finished.then(() => old.remove(), () => old.remove());
    now.animate([{ opacity: 0, transform: `translateX(${way * 34}px)` }, { opacity: 1, transform: "none" }], { duration: 320, delay: way ? 40 : 60, easing: EASE, fill: "backwards" });
  }

  function set(on) {
    if (open === on) return;
    if (on && !guides) load().then(() => draw(0));
    if (on) draw();
    const inside = panel.contains(document.activeElement);
    open = on;
    root.classList.toggle("helping", on);
    panel.inert = !on;
    document.querySelectorAll("[data-help]").forEach((b) => b.setAttribute("aria-expanded", on));
    if (on) $("button", box)?.focus({ preventScroll: true });
    else if (inside) [from, ...document.querySelectorAll("[data-help]")].find((b) => b?.offsetWidth)?.focus({ preventScroll: true });
  }

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-help],[data-help-x],[data-help-back],[data-guide],#helpVeil");
    if (!t) return;
    if (t.matches("[data-help]")) {
      from = t;
      if (!open) title = "";
      set(!open);
    } else if (t.dataset.guide) {
      title = t.dataset.guide;
      draw(1);
      $("[data-help-back]", box.lastElementChild)?.focus({ preventScroll: true });
    } else if (t.matches("[data-help-back]")) {
      const was = title;
      title = "";
      draw(-1);
      [...box.lastElementChild.querySelectorAll("[data-guide]")].find((b) => b.dataset.guide === was)?.focus({ preventScroll: true });
    } else set(false);
  });
  document.addEventListener("keydown", (e) => { // the new server window and a bubble close first
    if (e.key === "Escape" && open && $("#newVeil").hidden) set(false);
  });

  // Another page: an open guide stays, so you can do its steps. The list shows the guides of the new page.
  const moved = () => open && !title && draw(0);
  document.addEventListener("mcg:tab", moved);
  document.addEventListener("mcg:view", () => {
    if (phone.matches) set(false);
    moved();
  });

  // The page gets narrower while the panel opens: the green blocks go along.
  let wide = 0;
  new ResizeObserver(([x]) => {
    const w = Math.round(x.contentRect.width);
    if (wide && w !== wide) dispatchEvent(new Event("resize"));
    wide = w;
  }).observe($(".main"));

  addEventListener("pagehide", () => {
    try {
      if (open && !phone.matches) sessionStorage[KEEP] = JSON.stringify({ title, top: panel.scrollTop, src: panel.dataset.src, guides });
      else delete sessionStorage[KEEP];
    } catch { /* no room */ }
  });
  try {
    const k = JSON.parse(sessionStorage[KEEP] || "null");
    delete sessionStorage[KEEP];
    if (k && k.src === panel.dataset.src && k.guides && !phone.matches) {
      ({ title, guides } = k);
      loading = Promise.resolve();
      root.classList.add("still");
      draw();
      open = true;
      root.classList.add("helping");
      panel.inert = false;
      document.querySelectorAll("[data-help]").forEach((b) => b.setAttribute("aria-expanded", true));
      panel.scrollTop = k.top;
      void panel.offsetWidth;
      requestAnimationFrame(() => root.classList.remove("still"));
    }
  } catch { /* the panel stays closed */ }
  setTimeout(load, 2500); // after the page itself, so the first press is quick
})();
