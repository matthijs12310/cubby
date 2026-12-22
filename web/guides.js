/* Help: the guides of guides.md in a panel at the side (computer) or from below (phone). First the ones for the open page. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const root = document.documentElement;
  const panel = $("#help"), box = $("#helpIn"), veil = $("#helpVeil");
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), phone = matchMedia("(max-width:760px)");
  const EASE = "cubic-bezier(.2,.8,.2,1)";
  const KEEP = "cubbyHelp"; // so a refresh keeps the panel
  let guides = null, loading = null, open = false, title = "", from = null, more = false;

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
    return `<div class="gt"><h2>Help</h2>${close}</div>${list(guides.filter((x) => x.page === here))}<details class="gm"${more ? " open" : ""}><summary>More</summary>${list(guides.filter((x) => x.page !== here))}</details>`;
  }
  // way: 1 the new part comes from the right, -1 from the left, 0 it fades.
  function draw(way = null) {
    const next = html();
    if (next === shown && way !== 0) return;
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
    // Both parts go along together, like pages next to each other. 0: one fades into the other.
    const far = way * box.offsetWidth;
    const by = { duration: way ? 380 : 220, easing: way ? "cubic-bezier(.3,.7,.1,1)" : "ease", fill: "both" };
    old.classList.add("ghost");
    old.inert = true;
    old.style.top = `${18 - top}px`;
    old.animate(way ? [{ transform: "none" }, { transform: `translateX(${-far}px)` }] : [{ opacity: 1 }, { opacity: 0 }], by).finished.then(() => old.remove(), () => old.remove());
    now.animate(way ? [{ transform: `translateX(${far}px)` }, { transform: "none" }] : [{ opacity: 0 }, { opacity: 1 }], { ...by, fill: "backwards" });
  }

  // On a wide screen the page gets narrower next to the panel. Making it narrower bit by bit lets the cards jump between
  // the rows, so it changes once and the browser moves every part from its old place to the new one.
  const PARTS = ".card,.con,.scr,.addc,.tabs,.head>*,.kinds h2,.stale,.stats>.qm";
  let going = 0;
  function turn(change) {
    if (!document.startViewTransition || calm.matches || !matchMedia("(min-width:1101px)").matches) return change();
    const me = ++going;
    const parts = [...document.querySelectorAll(".view:not([hidden])")].flatMap((v) => [...v.querySelectorAll(PARTS)])
      .filter((el) => el.offsetWidth && el.getBoundingClientRect().top < innerHeight * 1.5 && el.getBoundingClientRect().bottom > -200).slice(0, 40);
    const name = (on) => [panel, ...parts].forEach((el, i) => {
      el.style.viewTransitionName = on ? (i ? `part-${i}` : "help") : "";
      el.style.viewTransitionClass = on && i ? (el.matches(".card") ? "box" : el.matches(".con,.scr") ? "box deep" : "") : "";
    });
    name(true);
    root.classList.add("helpgo");
    const run = document.startViewTransition(() => {
      root.classList.add("still");
      change();
      void panel.offsetWidth;
      dispatchEvent(new Event("resize"));
      void panel.offsetWidth;
      root.classList.remove("still");
    });
    run.ready.catch(() => {}); // pressed again before it was done
    run.finished.finally(() => {
      if (me !== going) return;
      name(false);
      root.classList.remove("helpgo");
    });
  }

  function set(on) {
    if (open === on) return;
    if (on && !guides) load().then(() => draw(0));
    if (on) draw();
    const inside = panel.contains(document.activeElement);
    open = on;
    panel.inert = !on;
    turn(() => root.classList.toggle("helping", on));
    document.querySelectorAll("[data-help]").forEach((b) => b.setAttribute("aria-expanded", on));
    if (on) $("button", box)?.focus({ preventScroll: true });
    else if (inside) [from, ...document.querySelectorAll("[data-help]")].find((b) => b?.offsetWidth)?.focus({ preventScroll: true });
  }

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-help],[data-help-x],[data-help-back],[data-guide],#helpVeil");
    if (!t) return;
    if (t.matches("[data-help]")) {
      from = t;
      if (!open) [title, more] = ["", false];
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
  box.addEventListener("click", (e) => { // servers.js opens and closes it
    const d = e.target.closest("summary")?.parentElement;
    if (d) more = !d.open || d.classList.contains("closing");
  }, true);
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
      if (open && !phone.matches) sessionStorage[KEEP] = JSON.stringify({ title, more, top: panel.scrollTop, src: panel.dataset.src, guides });
      else delete sessionStorage[KEEP];
    } catch { /* no room */ }
  });
  try {
    const k = JSON.parse(sessionStorage[KEEP] || "null");
    delete sessionStorage[KEEP];
    if (k && k.src === panel.dataset.src && k.guides && !phone.matches) {
      ({ title, more, guides } = k);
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
