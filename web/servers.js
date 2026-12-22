/* Home, Minecraft and Windows VPS pages. Loaded after app.js. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  async function api(method, url, body, raw, signal) {
    // keepalive: a settings change still arrives when the page closes right after it.
    const opt = { method, cache: "no-store", headers: {}, keepalive: method === "PATCH", signal };
    if (raw !== undefined) opt.body = raw;
    else if (body !== undefined) {
      opt.body = JSON.stringify(body);
      opt.headers["Content-Type"] = "application/json";
    }
    const r = await fetch(url, opt);
    if (r.status === 401) {
      location.href = "/login" + location.hash;
      throw new Error("Signed out");
    }
    let j = {};
    try { j = await r.json(); } catch { j = { ok: r.ok }; }
    if (!r.ok || j.ok === false) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }

  async function copy(text, what, btn) {
    try {
      await navigator.clipboard.writeText(text);
      btn.classList.add("done"); // the text rolls to "Copied"
      setTimeout(() => btn.classList.remove("done"), 1400);
    } catch {
      bubble(btn, `<b>${esc(what)}</b><input class="in m" readonly value="${esc(text)}" aria-label="${esc(what)}">`);
    }
  }

  // A message is a line that opens under the thing it is about. It closes by itself, or when you type in the field.
  function say(el, text, bad = false) {
    const field = el?.matches?.("input") ? el : null;
    const at = (el?.isConnected && visible(el) && (el.closest(".head") || el.closest("[data-row]") || el.closest("h2, li, .rowi, .lb, .f") || el))
      || $$(".view:not([hidden]) .head, .view:not([hidden]) .stats").find(visible); // that thing is not on the screen any more
    if (!at) return;
    const old = at.matches("#mcFound li") ? $(".ln", at) : at.nextElementSibling;
    if (old?.matches(".ln:not(.bye)")) {
      if (old.textContent === text) return void old.animate([{ transform: "none" }, { transform: "translateX(5px)" }, { transform: "translateX(-5px)" }, { transform: "none" }], { duration: 220 });
      old.remove();
    }
    const l = document.createElement(at.matches("li:not(#mcFound li)") ? "li" : "div");
    l.className = `ln ${bad ? "bad" : ""}`;
    l.setAttribute("role", bad ? "alert" : "status");
    l.innerHTML = `${bad ? "" : ic("check", 16)}<span>${esc(text)}</span>`;
    l.hidden = true;
    l._row = at.dataset.row; // a redraw puts it back under the same thing
    lineAt(at, l);
    show(l, true);
    const close = () => {
      if (l.classList.contains("bye")) return;
      l.classList.add("bye");
      show(l, false);
      setTimeout(() => l.remove(), 330);
    };
    if (!field) return void setTimeout(close, bad ? 8000 : 5000);
    field.classList.add("badf");
    field.addEventListener("input", () => { field.classList.remove("badf"); close(); }, { once: true });
  }
  const lineAt = (at, l) => (at.matches("#mcFound li") ? at.append(l) : at.after(l)); // that list has columns
  addEventListener("hashchange", () => $$(".ln").forEach((l) => l.remove()));

  // A bubble at the button. Gives the value of the button that is pressed in it, or "" when it is closed.
  function bubble(at, html) {
    $(".bub:not(.bye)")?._close("");
    const b = document.createElement("div");
    b.className = "bub";
    b.setAttribute("role", "alertdialog");
    b.innerHTML = html;
    document.body.append(b);
    const box = at?.isConnected ? at.getBoundingClientRect() : { left: innerWidth / 2, top: innerHeight / 2, bottom: innerHeight / 2, width: 0 };
    const mid = box.left + box.width / 2;
    const left = Math.max(10, Math.min(innerWidth - b.offsetWidth - 10, mid - b.offsetWidth / 2));
    const above = box.top - b.offsetHeight - 14 > 8;
    b.classList.toggle("under", !above);
    b.style.cssText = `left:${left}px;top:${above ? box.top - b.offsetHeight - 13 : box.bottom + 13}px;--tip:${Math.max(18, Math.min(b.offsetWidth - 18, mid - left))}px`;
    return new Promise((done) => {
      const out = (e) => {
        if (b.contains(e.target)) return;
        e.stopPropagation(); // this press only closes the bubble, not the window behind it
        b._close("");
      };
      const esckey = (e) => {
        if (e.key !== "Escape") return;
        e.stopPropagation();
        b._close("");
      };
      b._close = (v) => {
        removeEventListener("mousedown", out, true);
        removeEventListener("keydown", esckey, true);
        removeEventListener("wheel", out, true);
        removeEventListener("hashchange", gone);
        bye(b);
        if (at?.isConnected) at.focus?.({ preventScroll: true });
        done(v);
      };
      const gone = () => b._close("");
      addEventListener("mousedown", out, true);
      addEventListener("keydown", esckey, true);
      addEventListener("wheel", out, { capture: true, passive: true });
      addEventListener("hashchange", gone);
      b.addEventListener("click", (e) => {
        const x = e.target.closest("[data-v]");
        if (x) b._close(x.dataset.v);
      });
      ($("input", b) || $("[data-v]", b))?.focus({ preventScroll: true });
      $("input", b)?.select();
    });
  }
  // The flask: something that is still a test. What it means shows when you hover over it, or tap it on a phone.
  const EXP = "Nightly version, still experimental. It can crash or damage your world.";
  const flask = (text = EXP, size = 16) => `<span class="exp" role="img" aria-label="${text}" data-hint="${text}">${ic("flask", size)}</span>`;
  let hinted = null;
  function hint(at) {
    if (at === hinted) return;
    hinted = at;
    $(".hint")?.remove();
    if (!at) return;
    const b = Object.assign(document.createElement("div"), { className: "hint", textContent: at.dataset.hint });
    document.body.append(b);
    const box = at.getBoundingClientRect(), above = box.top - b.offsetHeight - 10;
    b.style.left = `${Math.max(10, Math.min(innerWidth - b.offsetWidth - 10, box.left + box.width / 2 - b.offsetWidth / 2))}px`;
    b.style.top = `${above > 8 ? above : box.bottom + 10}px`;
  }
  addEventListener("pointerover", (e) => e.pointerType !== "touch" && hint(e.target.closest?.("[data-hint]")));
  addEventListener("focusin", (e) => hint(e.target.matches?.(":focus-visible") ? $("[data-hint]", e.target) : null));
  addEventListener("click", (e) => {
    const at = e.target.closest?.("[data-hint]");
    if (!at || !matchMedia("(hover: none)").matches) return hint(null);
    e.preventDefault(); // a tap on the flask only explains, it does not pick
    e.stopPropagation();
    hint(at === hinted ? null : at);
  }, true);
  ["scroll", "hashchange", "keydown"].forEach((n) => addEventListener(n, (e) => e.key !== "Tab" && hint(null), true));
  // Gone with the flask it was about.
  new MutationObserver(() => hinted && !hinted.isConnected && hint(null)).observe(document.body, { childList: true, subtree: true });

  const ask = async (at, title, text, yes, no = "Keep") =>
    "yes" === await bubble(at, `<b>${esc(title)}</b>${text ? `<p class="dim small">${esc(text)}</p>` : ""}<div class="f"><button type="button" class="btn g" data-v="">${no}</button><button type="button" class="btn kill g" data-v="yes">${yes}</button></div>`);

  // Busy sign for small buttons: a little cube, its sides light up one after the other.
  const SPIN = '<span class="spin"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.500l8.500 4.500L12 11.500 3.500 7z"/><path d="M21 8.200v9L12.700 22v-9.300z"/><path d="M3 8.200l8.300 4.500V22L3 17.200z"/></svg></span>';

  // A button that is busy: its icon is that cube, then a check mark.
  async function work(btn, fn) {
    if (btn.classList.contains("working")) return false;
    const old = $(".i", btn);
    const slot = Object.assign(document.createElement("i"), { innerHTML: SPIN }).firstChild;
    if (old) old.replaceWith(slot);
    else btn.prepend(slot);
    btn.classList.add("working");
    const back = () => {
      if (old) slot.replaceWith(old);
      else slot.remove();
    };
    try {
      await fn();
      slot.className = "tick";
      slot.innerHTML = ic("check", 16);
      setTimeout(back, 1600);
      return true;
    } catch (e) {
      back();
      say(btn, e.message, true);
      return false;
    } finally {
      btn.classList.remove("working");
    }
  }

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtSize = (b) => (b > 1 << 30 ? (b / (1 << 30)).toFixed(1) + " GB" : b > 1 << 20 ? (b / (1 << 20)).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
  const fmtTime = (t) => (t ? new Date(t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
  const ago = (t) => {
    const s = Math.max(0, Date.now() / 1000 - t);
    return s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
  };
  const ic = (name, size = 18) => `<svg class="i" width="${size}" height="${size}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  // The icon of a server: a drawn one, or its own picture.
  const srvIc = (s, size = 18) => {
    const own = s.icon?.split("own:")[1];
    return serverIcon(s.icon || "", size, own ? `/api/mc/servers/${esc(s.id)}/pic/icon?v=${own}` : "");
  };
  /* What moves by itself when a part of the page is drawn again:
     data-slide  the green block goes to the picked choice
     data-pane   the content of that choice comes in from the side (data-n is its place in the order)
     data-word   other words (or another data-v) fade in
     data-grow   it grows or shrinks to its new height, and what is below moves along
     data-wide   the same for the width
     data-list   its parts (data-item) come in, go away and move to their new place */
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const EASE = { duration: 300, easing: "cubic-bezier(.2,.8,.2,1)" };
  // Draws without any movement: for another server, and for the page as you left it.
  let still = false;
  function drawStill(fn) {
    const was = still;
    still = true;
    document.documentElement.classList.add("still");
    try {
      fn();
      void document.body.offsetWidth;
    } finally {
      still = was;
      if (!was) document.documentElement.classList.remove("still");
    }
  }
  const parts = (root, name) => [...(root.matches?.(`[${name}]`) ? [root] : []), ...$$(`[${name}]`, root)];
  const slideAt = {};

  function slideSee(g) { // where the block is now, also in the middle of a movement
    const u = $(":scope > .blk", g);
    if (!u || !g.offsetWidth) return;
    const c = getComputedStyle(u);
    const m = new DOMMatrix(c.transform);
    slideAt[g.dataset.slide] = { x: m.m41, y: m.m42, w: parseFloat(c.width), h: parseFloat(c.height), o: Number(c.opacity) };
  }
  function slideBlocks(root, animate = false) {
    for (const g of parts(root, "data-slide")) {
      if (!g.offsetWidth) continue;
      let u = $(":scope > .blk", g);
      if (u) slideSee(g);
      else g.prepend((u = Object.assign(document.createElement("u"), { className: "blk" })));
      const p = $$(".op", g).find((x) => x.matches("[aria-pressed=true], :has(input:checked)"));
      const from = slideAt[g.dataset.slide];
      const to = p ? { x: p.offsetLeft, y: p.offsetTop, w: p.offsetWidth, h: p.offsetHeight, o: 1 } : { ...(from || { x: 0, y: 0, w: 0, h: 0 }), o: 0 };
      const css = (v) => ({ opacity: v.o, width: `${v.w}px`, height: `${v.h}px`, transform: `translate(${v.x}px,${v.y}px)` });
      u._go?.cancel();
      Object.assign(u.style, css(to));
      slideAt[g.dataset.slide] = to;
      if (!animate || !from || still || calm.matches || Object.keys(to).every((k) => Math.abs(to[k] - from[k]) < 0.5)) continue;
      u._go = u.animate([css(from.o < 0.05 ? { ...to, o: from.o } : from), css(to)], EASE);
    }
  }
  // The block goes at once, it does not wait for the answer of the server.
  document.addEventListener("change", (e) => {
    const g = e.target.closest("[data-slide]");
    if (g) slideBlocks(g, true);
  }, true);

  // Buttons where one is pressed: only another choice keeps the same buttons, so their colors move too.
  function putPicks(el, html) {
    const bare = html.replace(/aria-pressed="\w+"/g, "");
    if (el._bare !== bare || !el._html) {
      el._bare = bare;
      return put(el, html);
    }
    if (el._html === html) return;
    el._html = html;
    const on = [...html.matchAll(/aria-pressed="(\w+)"/g)].map((m) => m[1]);
    $$("[aria-pressed]", el).forEach((b, i) => b.setAttribute("aria-pressed", on[i]));
    slideBlocks(el, true);
  }

  const visible = (el) => el.offsetWidth > 0 || el.offsetHeight > 0;

  // Goes from one size to another. A new change takes over from where the last one is.
  function tween(el, side, from, to, done) {
    el._tween = null;
    el.style.overflow = "";
    if (still || calm.matches || Math.abs(from - to) < 2) return done?.();
    el.style.overflow = "hidden";
    const a = (el._tween = el.animate([{ [side]: `${from}px` }, { [side]: `${to}px` }], EASE));
    a.onfinish = () => {
      if (el._tween !== a) return;
      el._tween = null;
      el.style.overflow = "";
      done?.();
    };
  }

  // Shows or hides a part: the space for it opens or closes.
  function show(el, on) {
    if ((el._on ?? !el.hidden) === on) return;
    el._on = on;
    el._show?.cancel();
    el.style.overflow = "";
    if (still || calm.matches || !visible(el.parentElement)) return void (el.hidden = !on);
    el.hidden = false;
    const c = getComputedStyle(el);
    const gap = parseFloat(getComputedStyle(el.parentElement).rowGap) || 0;
    const full = { height: `${el.offsetHeight}px`, paddingTop: c.paddingTop, paddingBottom: c.paddingBottom, marginBottom: c.marginBottom, minHeight: 0, opacity: 1 };
    const flat = { height: 0, paddingTop: 0, paddingBottom: 0, marginBottom: `${-gap}px`, minHeight: 0, opacity: 0 };
    el.style.overflow = "hidden";
    el._show = el.animate(on ? [flat, full] : [full, flat], EASE);
    el._show.onfinish = () => { el.style.overflow = ""; el.hidden = !el._on; };
  }

  // Shows or hides a part that lies on top of something.
  function fade(el, on, done) {
    if ((el._on ?? !el.hidden) === on) return;
    el._on = on;
    el._show?.cancel();
    if (still || calm.matches || !visible(el.parentElement)) { el.hidden = !on; return done?.(); }
    el.hidden = false;
    el._show = el.animate([{ opacity: on ? 0 : 1 }, { opacity: on ? 1 : 0 }], { duration: 350, easing: "ease" });
    el._show.onfinish = () => { el.hidden = !el._on; done?.(); };
  }

  // Other words fade in. Only another number does not.
  function words(el, t) {
    const old = el.textContent;
    if (old === t) return;
    const who = el.closest(".who"); // the name block gets wider or narrower, Start is next to it
    const from = who?.offsetWidth;
    el.textContent = t;
    if (from && old) {
      who._tween?.cancel();
      who._tween = null;
      tween(who, "width", from, who.offsetWidth);
    }
    if (old && !still && !calm.matches && old.replace(/\d+/g, "0") !== t.replace(/\d+/g, "0")) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 300 });
  }

  /* ---- themes. The colors are in themes.css */
  const THEMES = [["", "Cubby"], ["ocean", "Ocean"], ["ember", "Ember"], ["berry", "Berry"], ["light", "Light"], ["sky", "Sky"]];
  const themeTiles = (now, more = "") => `<div class="themes">${more}${THEMES.map(([id, name]) => `<button type="button" data-v="t:${id}" aria-pressed="${id === now}"><span class="sw3" data-theme="${id || "cubby"}"></span>${name}</button>`).join("")}</div>`;
  // The page fades from the old colors to the new ones.
  function themeShow(id) {
    const change = () => {
      const root = document.documentElement;
      if (id) root.dataset.theme = id;
      else delete root.dataset.theme;
      const css = getComputedStyle(root);
      $('meta[name="theme-color"]').content = css.getPropertyValue("--bg").trim();
      $('meta[name="color-scheme"]').content = css.colorScheme.includes("light") ? "light" : "dark";
    };
    if (document.startViewTransition && !calm.matches) document.startViewTransition(change);
    else change();
  }
  async function themePick(at) {
    const old = document.documentElement.dataset.theme || "";
    const v = await bubble(at, themeTiles(old));
    if (!v?.startsWith("t:") || v.slice(2) === old) return;
    themeShow(v.slice(2));
    try {
      await api("POST", "/api/theme", { theme: v.slice(2) });
      document.dispatchEvent(new Event("mcg:theme"));
    } catch (e) {
      themeShow(old);
      say(at, e.message, true);
    }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest('[data-act="theme"]');
    if (b) themePick(b);
  });

  // Takes a bubble away.
  function bye(el) {
    if (!el || el.classList.contains("bye")) return;
    el.classList.add("bye");
    if (calm.matches) return el.remove();
    el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.9)" }], { duration: 160, easing: "ease-in", fill: "forwards" }).onfinish = () => el.remove();
  }

  // Opening and closing "Exact size" and the like.
  document.addEventListener("click", (e) => {
    const sum = e.target.closest("summary");
    if (!sum || calm.matches) return;
    e.preventDefault();
    const d = sum.parentElement;
    const open = !d.open || d.classList.contains("closing");
    const from = d.offsetHeight;
    d._tween?.cancel();
    d.open = true;
    d.classList.toggle("closing", !open);
    tween(d, "height", from, open ? d.offsetHeight : sum.offsetHeight, () => {
      if (!open) d.open = false;
      d.classList.remove("closing");
    });
  });

  const itemsOf = (list) => {
    const at = list.getBoundingClientRect();
    return new Map($$("[data-item]", list).map((el) => {
      const b = el.getBoundingClientRect();
      const part = el.parentElement.closest("[data-item]")?.getBoundingClientRect() || at;
      return [el.dataset.item, { el, x: b.left - part.left, y: b.top - part.top, w: b.width, h: b.height, part: el.parentElement.closest("[data-item]")?.dataset.item }];
    }));
  };

  function listMoves(list, old) {
    if (!old.size) return; // the first time: nothing to compare with
    const now = itemsOf(list);
    const time = { ...EASE, duration: 380 };
    for (const [key, n] of now) {
      const o = old.get(key);
      if (n.el.hasAttribute("data-still")) continue; // what is above it already moves it
      if (!o) n.el.animate([{ opacity: 0, transform: "scale(.85)" }, { opacity: 1, transform: "none" }], time);
      else if (Math.abs(o.x - n.x) + Math.abs(o.y - n.y) > 1) n.el.animate([{ transform: `translate(${o.x - n.x}px,${o.y - n.y}px)` }, { transform: "none" }], time);
    }
    for (const [key, o] of old) {
      if (now.has(key)) continue;
      const ghost = o.el; // the old one, only to look at while it fades away
      for (const x of [ghost, ...$$("*", ghost)]) for (const a of ["data-item", "data-key", "data-id", "id"]) x.removeAttribute(a);
      ghost.setAttribute("aria-hidden", "true");
      ghost.inert = true;
      ghost.classList.add("ghost");
      ghost.style.cssText = `left:${o.x}px;top:${o.y}px;width:${o.w}px;height:${o.h}px`;
      (now.get(o.part)?.el || list).append(ghost);
      ghost.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.85)" }], { duration: 220, easing: "ease-in", fill: "forwards" }).onfinish = () => ghost.remove();
    }
  }

  function moving(root, change) {
    const lists = still || calm.matches ? [] : parts(root, "data-list").filter(visible).map((l) => [l, itemsOf(l)]);
    const before = {};
    const size = {};
    for (const [name, side] of [["grow", "offsetHeight"], ["wide", "offsetWidth"]]) {
      for (const g of parts(root, `data-${name}`)) if (g._grown && visible(g.parentElement)) size[name + g.dataset[name]] = g[side];
    }
    for (const p of parts(root, "data-pane")) if (p.offsetParent) before[p.dataset.pane] = { n: Number(p.dataset.n), h: p.offsetHeight };
    const lines = $$(".ln", root).filter((l) => l._row);
    parts(root, "data-slide").forEach(slideSee);
    change();
    for (const l of lines) {
      const at = $$("[data-row]", root).find((x) => x.dataset.row === l._row);
      if (at) lineAt(at, l);
    }
    slideBlocks(root, true);
    if (still) for (const g of $$("[data-grow], [data-wide]", root).concat(root)) g._grown = true;
    if (still) for (const el of parts(root, "data-word")) sinces[`word:${el.dataset.word}`] = { v: el.dataset.v ?? el.textContent.replace(/\d+/g, "0"), t: -1e6 };
    if (still || calm.matches) return;
    for (const [l, old] of lists) listMoves(l, old);
    for (const p of parts(root, "data-pane")) {
      const old = before[p.dataset.pane];
      const n = Number(p.dataset.n);
      if (!old || !p.offsetParent) continue;
      p._tween?.cancel();
      tween(p, "height", old.h, p.offsetHeight);
      if (old.n !== n) p.firstElementChild?.animate([{ opacity: 0, transform: `translateX(${n > old.n ? 50 : -50}px)` }, { opacity: 1, transform: "none" }], EASE);
    }
    for (const [name, side, css] of [["grow", "offsetHeight", "height"], ["wide", "offsetWidth", "width"]]) {
      for (const g of parts(root, `data-${name}`)) {
        const from = size[name + g.dataset[name]];
        g._grown = true;
        if (from === undefined || !visible(g.parentElement)) continue;
        g._tween?.cancel();
        tween(g, css, from, g[side]);
      }
    }
    for (const el of parts(root, "data-word")) {
      const t = since(`word:${el.dataset.word}`, el.dataset.v ?? el.textContent.replace(/\d+/g, "0"));
      if (t < 350) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 350 }).currentTime = t;
    }
  }
  // How long ago (ms) something got its value. A redraw in the middle of a movement goes on from there.
  const sinces = {};
  function since(key, v) {
    const now = performance.now();
    const o = sinces[key];
    if (!o) sinces[key] = { v, t: -1e6 };
    else if (o.v !== v) sinces[key] = { v, t: now };
    return now - sinces[key].t;
  }
  addEventListener("resize", () => slideBlocks(document));
  document.fonts?.ready.then(() => slideBlocks(document));

  // No redraw while nothing changed: keeps the focus and the animations.
  function put(el, html) {
    if (el._html === html) return false;
    // A bar goes on from where it is now, also when it is drawn again.
    for (const i of $$("i[data-key]", el)) {
      const now = getComputedStyle(i).transform;
      if (now.startsWith("matrix")) fillAt[i.dataset.key] = new DOMMatrix(now).a;
    }
    const blank = new Set($$("[data-val]", el).filter((v) => v.textContent === "-").map((v) => v.dataset.val));
    if (!html && el.dataset.grow && el._html && visible(el) && !calm.matches) { // it goes away: close the space first
      const from = el.offsetHeight;
      el._html = "";
      el._tween?.cancel();
      el.animate([{ opacity: 1 }, { opacity: 0 }], EASE);
      tween(el, "height", from, 0, () => { if (!el._html) el.innerHTML = ""; });
      return true;
    }
    let bars = [];
    const goOn = enterClock(el);
    moving(el, () => {
      el.innerHTML = el._html = html;
      goOn();
      // Set the old place before the browser measures anything, or the bar starts full.
      bars = $$("i[data-key]", el);
      for (const i of bars) {
        i.style.transition = "none";
        i.style.transform = `scaleX(${fillAt[i.dataset.key] ?? 0})`;
        i.style.animationDelay = `${-(performance.now() % 1800)}ms`; // the glow goes on too
      }
    });
    if (bars.length) void el.offsetWidth;
    for (const i of bars) {
      i.style.transition = "";
      i.style.transform = `scaleX(${i.dataset.to})`;
      fillAt[i.dataset.key] = Number(i.dataset.to);
    }
    if (blank.size && !still && !calm.matches) for (const v of $$("[data-val]", el)) if (blank.has(v.dataset.val) && v.textContent !== "-") v.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 350 });
    return true;
  }
  const cp = (text, { label = text, what = "Address", cls = "btn", mono = label === text } = {}) =>
    `<button type="button" class="${cls} cp" data-copy="${esc(text)}" data-copy-what="${what}" title="Copy"><span class="ro cut"><span class="${mono ? "m cut" : ""}">${esc(label)}</span><span>Copied</span></span>${ic("copy", 16)}</button>`;

  // Start fills the button up, Stop empties it: as far as the server really is.
  const fillAt = {};
  const fillTo = {}; // never goes back during one start or stop
  function fillBtn(key, down, label, progress) {
    const k = `${key}:${down}`;
    delete fillAt[`${key}:${!down}`];
    delete fillTo[`${key}:${!down}`];
    fillAt[k] ??= down ? 1 : 0;
    const done = (fillTo[k] = Math.max(0.03, fillTo[k] || 0, Math.min(1, progress || 0)));
    return `<button type="button" class="btn fillb ${down ? "off" : ""}" disabled><i data-key="${esc(k)}" data-to="${down ? 1 - done : done}"></i><span data-word="fill:${esc(key)}">${label}</span></button>`;
  }
  // Start and Stop: the cube draws itself as far as the server is. Stop takes the lines away again.
  function cubeBtn(key, down, label, progress) {
    const k = `${key}:${down}`;
    delete fillTo[`${key}:${!down}`];
    const done = (fillTo[k] = Math.max(0.03, fillTo[k] || 0, Math.min(1, progress || 0)));
    return `<button type="button" class="btn fillb draw ${down ? "off" : ""}" disabled title="${esc(label)}" aria-label="${esc(label)}"><cube-draw key="${esc(k)}" to="${down ? 1 - done : done}"></cube-draw></button>`;
  }
  const fillDone = (key) => { window.cubeForget?.(key); for (const k of [`${key}:true`, `${key}:false`]) { delete fillAt[k]; delete fillTo[k]; } };

  // A 1 is narrower than an 8.
  const pen = document.createElement("canvas").getContext("2d");
  function digitWidths(el) {
    const digits = (el._text || "").replace(/\D/g, "");
    const c = getComputedStyle(el);
    pen.font = `${c.fontWeight} 100px ${c.fontFamily}`;
    $$(".dg", el).forEach((d, i) => (d.style.width = `${pen.measureText(digits[i]).width / 100}em`));
  }
  document.fonts?.ready.then(() => $$(".num-roll").forEach((n) => digitWidths(n.parentElement)));

  // Every digit rolls to its new value.
  function roll(el, text) {
    text = String(text);
    if (el._text === text) return;
    const same = !still && el._text && el._text.replace(/\d/g, "0") === text.replace(/\d/g, "0");
    el._text = text;
    el.setAttribute("aria-label", text);
    if (!same) {
      const digit = '<span class="dg"><span>0\n1\n2\n3\n4\n5\n6\n7\n8\n9</span></span>';
      el.innerHTML = `<span class="num-roll" aria-hidden="true">${[...text].map((c) => (/\d/.test(c) ? digit : esc(c))).join("")}</span>`;
      void el.offsetWidth;
    }
    const digits = text.replace(/\D/g, "");
    $$(".dg span", el).forEach((d, i) => (d.style.transform = `translateY(${digits[i] * -10}%)`));
    digitWidths(el);
  }

  // A page opens one by one.
  let swapping = false; // another server: its page is there already, see mcSwap
  function enter(el, one = false) {
    if (swapping) return;
    el.classList.remove("enter", "one");
    void el.offsetWidth;
    el.classList.add("enter");
    el.classList.toggle("one", one);
    clearTimeout(el._enter);
    el._enter = setTimeout(() => el.classList.remove("enter", "one"), 800);
  }
  // New figures came in while the page still opens: the new parts get the clock of the old ones, so nothing starts over or jumps.
  const entering = (el) => el.getAnimations({ subtree: true }).filter((a) => ["up", "wipe", "grow"].includes(a.animationName));
  function enterClock(el) { // gives what to do with the new parts
    const page = el._html && el.closest(".enter");
    if (!page) return () => {};
    const old = entering(page);
    const start = old.find((a) => a.startTime != null)?.startTime;
    return () => {
      if (!old.length) for (const a of entering(el)) a.finish();
      else if (start != null) for (const a of entering(el)) a.startTime = start;
    };
  }

  // Colored letters for players. A player who just joined pops in.
  const seen = {};
  function faces(sid, names, row = false) {
    const old = seen[`${sid}${row}`];
    seen[`${sid}${row}`] = new Set(names);
    return names.map((n) => {
      const face = `<span class="av a${(n.charCodeAt(0) * 3 + n.charCodeAt(1)) % 4 || 0} ${old && !old.has(n) ? "new" : ""}" title="${esc(n)}">${esc(n[0].toUpperCase())}</span>`;
      return row ? `<div class="rowi">${face}<span class="cut">${esc(n)}</span></div>` : face;
    }).join("");
  }
  const go = (name) => document.dispatchEvent(new CustomEvent("mcg:go", { detail: name }));
  let view = "home";

  /* =================================================================== Minecraft */
  const MC_LABEL = {
    stopped: "Off", preparing: "Preparing", starting: "Starting", running: "Running",
    stopping: "Stopping", restarting: "Restarting", error: "Error",
  };
  // These are in frontend/src/lib/minecraft.js.
  const { KINDS: MC_KINDS, SIZES: MC_PRESETS, kindOf: mcKind } = window.cubby.minecraft;
  let mcPricing = null;
  let mcLatest = {}; // kind -> the version that "Latest" is now
  const mcVer = (s) => [s.state?.version, s.version, mcLatest[mcKind(s).id]].find((v) => v && v !== "latest") || "Latest";
  const usd = (n) => "$" + n.toFixed(2);
  const mcPrice = (c) => window.cubby.minecraft.costPerHour(c, c.mode, mcPricing);
  const mcPriceText = (p) => (usd(p.low) === usd(p.high) ? `${usd(p.low)}/h` : `${usd(p.low)}-${p.high.toFixed(2)}/h`);
  const mcDot = (st) => ({ running: "on", stopped: "", error: "bad" }[st] ?? "busy");
  let mcServers = [];
  let mcLoaded = false;
  let mcReal = false; // the servers come from Modal, not from what this tab remembered
  let winReal = false;
  let mcSel = null; // selected server id
  let mcTab = "console";
  let mcLogSeq = 0;
  let mcLogFor = null;
  let mcLogBoot = null;
  let mcPollT = null;
  let mcVersionsFor = ""; // the kind whose versions are in the list

  // Servers that are being deleted stay in sight, with a red light over them, until they are really gone.
  const mcDeleting = new Map(); // id -> { s, i: its place, quiet: it was never in sight }
  function mcKeepDeleting() {
    for (const [id, d] of mcDeleting) {
      if (d.quiet) mcServers = mcServers.filter((s) => s.id !== id);
      else if (!mcServers.some((s) => s.id === id)) mcServers.splice(d.i, 0, d.s);
    }
  }

  // What this page remembers of a server: a new one with the same name has the same id.
  function mcForget(id) {
    for (const x of [mcLogs, mcPl, mcBackups, seen]) for (const k of Object.keys(x)) if (k === id || (x === seen && [`${id}true`, `${id}false`].includes(k))) delete x[k];
    if (mcFiles?.sid === id) mcFiles = null;
    if (mcLogFor === id) {
      mcLogFor = null;
      mcLogSeq = 0;
      mcLogBoot = null;
      $("#mcConsole").textContent = "";
    }
  }

  // Grey when there is nothing to delete, like on a new server. A server that is on has something, and says "Stop first".
  let mcCanFor = "";
  async function mcCan() {
    const s = mcCurrent();
    if (!s || mcTab !== "settings" || view !== "minecraft") return void (mcCanFor = "");
    const off = ["stopped", "error"].includes(s.state.status);
    const key = `${s.id} ${off}`;
    if (mcCanFor === key) return;
    const other = !mcCanFor.startsWith(`${s.id} `);
    mcCanFor = key;
    const set = (world, all) => [["#mcWorldBtn", world], ["#mcResetBtn", all]].forEach(([b, on]) => {
      $(b).disabled = !on;
      $(b).title = on ? "" : "Nothing to delete yet";
    });
    if (!off) return set(true, true);
    if (other) set(false, false); // until we know
    try {
      const j = await api("GET", `/api/mc/servers/${s.id}/reset`);
      if (mcCanFor === key) set(j.world, j.all);
    } catch {
      if (mcCanFor === key) set(true, true);
    }
  }

  // Deletes the world, or all but the settings and the backups.
  async function mcReset(btn, s, all) {
    if (!["stopped", "error"].includes(s.state.status)) return say(btn, "Stop the server first", true);
    const add = { mods: "mods, ", plugins: "plugins, " }[mcKind(s).adds] || "";
    if (!await ask(btn, all ? `Reset ${s.name}?` : "Delete the world?", all ? `World, ${add}players and files are gone for good. Settings, address and backups stay.` : "It is gone for good. Backups stay. The next start makes a new world.", all ? "Reset" : "Delete")) return;
    await mcFlushSave();
    if (!await work(btn, () => api("POST", `/api/mc/servers/${s.id}/reset`, { what: all ? "all" : "world" }))) return;
    if (all) mcForget(s.id);
    setTimeout(() => { mcCanFor = `${s.id} again`; mcCan(); }, 1700); // after the check mark
    say(btn, all ? "The next start is like the first one" : "The next start makes a new world");
    mcLoad();
  }

  async function mcDelete(s) {
    const quiet = !$$("#navServers [data-item]").some((x) => x.dataset.item === s.id);
    mcDeleting.set(s.id, { s, quiet, i: Math.max(0, mcServers.findIndex((x) => x.id === s.id)) });
    mcKeepDeleting();
    mcRenderList();
    homeRender();
    let bad = "";
    const least = new Promise((done) => setTimeout(done, quiet ? 0 : 900)); // long enough to see what happens
    try {
      await api("DELETE", `/api/mc/servers/${s.id}`);
    } catch (e) {
      bad = e.message;
    }
    await least;
    mcDeleting.delete(s.id);
    if (!bad) {
      mcServers = mcServers.filter((x) => x.id !== s.id);
      mcForget(s.id);
    }
    mcRenderList();
    homeRender();
    if (bad) say(null, bad, true);
    setTimeout(mcLoad, 500); // after the card is faded away
  }

  let mcEdits = 0; // changes made here: a list that was asked before one is old
  async function mcLoad() {
    try {
      const n = mcEdits;
      const j = await api("GET", "/api/mc/servers");
      if (n !== mcEdits) return mcLoad();
      const old = !mcReal;
      mcServers = j.servers || [];
      mcKeepDeleting();
      mcLoaded = true;
      mcPricing = j.pricing || null;
      mcLatest = j.latest || mcLatest;
      mcLatestText();
      mcRenderList();
      if (!mcServers.find((s) => s.id === mcSel && !s.draft && !mcDeleting.has(s.id))) mcSel = null;
      const first = mcServers.find((s) => !s.draft && !mcDeleting.has(s.id));
      if (!mcSel && first) {
        if (!mcOpenFromUrl()) mcSelect(first.id);
      } else if (!mcSel && view === "minecraft") go("home");
      else mcRenderDetail(old);
      mcReal = true;
      seenReal();
    } catch (e) {
      if (!mcReal) words($("#mcState"), "No connection");
      if (!mcLoaded || !mcReal) return homeRender(e.message);
    }
    homeRender();
  }

  function mcRenderList() {
    if (window.cubby.isWizardOpen() && $("#navServers")._html) return; // comes in when the window closes
    put($("#navServers"), mcServers.map((s) => mcDeleting.has(s.id) ? `<a class="it deleting" data-item="${esc(s.id)}" inert>${srvIc(s)}<span>${esc(s.name)}</span><i class="dot bad"></i><u class="sweep"></u></a>` : `<a class="it" data-item="${esc(s.id)}" ${s.draft ? `href="#" data-home="draft" data-id="${esc(s.id)}"` : `href="#minecraft/${esc(s.id)}"`}>
      ${srvIc(s)}<span>${esc(s.name)}</span>${s.draft ? ic("gear", 15) : `<i class="dot"></i>`}</a>`).join(""));
    // Not drawn again for this: the item under the mouse stays the same one.
    for (const a of $$("#navServers a.it:not(.deleting)")) {
      const s = mcServers.find((x) => x.id === a.dataset.item);
      if (!s) continue; // the last one is going away
      if (view === "minecraft" && s.id === mcSel) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
      const dot = a.querySelector(".dot");
      if (dot) dot.className = `dot ${mcDot(s.state.status)}`;
    }
  }

  function mcCurrent() {
    return mcServers.find((s) => s.id === mcSel) || null;
  }

  // Server and tab in the address (#minecraft/my-server/settings), so a refresh keeps them.
  function mcSyncUrl() {
    if (view !== "minecraft") return;
    const sid = mcSel ? `/${mcSel}${mcTab === "console" ? "" : `/${mcTab}`}` : "";
    history.replaceState(null, "", mcSel && mcTab === "files" ? filesUrl(filesIn()) : `#minecraft${sid}`);
  }

  // Opens the server and tab from the address. False when the address names no known server.
  function mcOpenFromUrl() {
    const [page, sid, tab, ...rest] = location.hash.split("/");
    if (page !== "#minecraft" || !mcServers.some((s) => s.id === sid && !s.draft && !mcDeleting.has(sid))) return false;
    mcTab = ["settings", "plugins", "backups", "players", "files"].includes(tab) ? tab : "console";
    if (mcTab === "files") files.path = ["servers", sid, ...rest.filter(Boolean).map(decodeURIComponent)].join("/");
    drawStill(() => {
      mcSelect(sid);
      mcSetTab(mcTab);
    });
    return true;
  }

  /* Auto-save: every change to an existing server is saved by itself. */
  let mcDirty = null; // id of the server with changes that are not sent yet
  let mcSaveT = null;
  let mcSaveQueue = Promise.resolve();

  function mcQueueSave(delay) {
    if (!mcSel) return;
    mcDirty = mcSel;
    clearTimeout(mcSaveT);
    mcSaveT = setTimeout(mcFlushSave, delay);
  }

  function mcFlushSave() {
    clearTimeout(mcSaveT);
    if (!mcDirty) return mcSaveQueue;
    const sid = mcDirty;
    const body = mcFormData();
    if (!body.name) {
      say($("#mcForm").name, "Give the server a name", true);
      return mcSaveQueue;
    }
    mcDirty = null;
    mcSaveQueue = mcSaveQueue.then(async () => {
      try {
        const j = await api("PATCH", `/api/mc/servers/${sid}`, body);
        const i = mcServers.findIndex((s) => s.id === sid);
        if (i >= 0) {
          mcServers[i] = { ...mcServers[i], ...j.server };
          mcRenderList();
          if (mcSel === sid) {
            mcRenderDetail();
            if (mcServers[i].state.status === "running") mcLoad(); // does it need a restart now?
          }
        }
      } catch (e) {
        if (!mcDirty) mcDirty = mcSel === sid ? sid : null; // try again with the next change
        const at = document.activeElement;
        say($("#mcForm").contains(at) ? at : null, `Not saved: ${e.message}`, true);
      }
    });
    return mcSaveQueue;
  }

  const mcLogs = {}; // server id -> its log when you went to another server

  /* From one server to another: most of the page is the same. So each part turns into the same part of the other server:
     what is equal stands still, other words fade, and a part with another size or place moves there. */
  const SWAP = "#mcIcon, .who, #mcAct, #mcJoin, #mcNotice, #mcTabs, .con, .card, .addp, #mcPlayersHint, #mcFilesTab";
  const wide = matchMedia("(min-width:761px)"); // where the list of servers is next to the page
  function mcSwap(change) {
    const root = document.documentElement;
    const name = (on) => {
      const n = {};
      for (const el of $$(SWAP, $("#mcDetail"))) {
        const body = el.closest("[data-tab-body]")?.dataset.tabBody || "top";
        const key = el.id || `${body}-${(n[body] = (n[body] || 0) + 1)}`;
        el.style.viewTransitionName = on && visible(el) ? `sw-${key}` : "";
        el.style.viewTransitionClass = on && el.matches(".card, .con") ? "box" : "";
      }
    };
    name(true);
    root.classList.add("swap");
    const run = document.startViewTransition(() => {
      swapping = true;
      try { change(); } finally { swapping = false; }
      name(true);
    });
    mcSwap.run = run;
    run.ready.catch(() => {}); // the next one came before this one was done
    run.finished.finally(() => {
      if (mcSwap.run !== run) return;
      name(false);
      root.classList.remove("swap");
    });
  }

  function mcSelect(id) {
    if (mcSel !== id) {
      mcFlushSave(); // reads the form of the old server first
      mcDirty = null;
    }
    if (mcSel !== id) {
      const pre = $("#mcConsole");
      if (mcLogFor) mcLogs[mcLogFor] = { seq: mcLogSeq, boot: mcLogBoot, text: pre.textContent.slice(-30000) };
      const log = mcLogs[id]; // what you saw of it before
      mcGlide = false;
      mcLogSeq = log?.seq || 0;
      mcLogFor = log ? id : null;
      mcLogBoot = log?.boot || null;
      pre.textContent = log?.text || "";
    }
    const changed = mcSel !== id;
    mcSel = id;
    mcRenderList();
    if (changed) drawStill(() => mcRenderDetail(true));
    else mcRenderDetail(true);
    if (changed) {
      mcFollow = true;
      $("#mcConsole").scrollTop = 1e9;
    }
    if (changed && view === "minecraft") enter($("#mcDetail"));
    if (["plugins", "backups"].includes(mcTab)) mcLoadFiles();
    if (changed && mcTab === "files") filesOpen();
    mcLoadPlayers(true);
    mcSyncUrl();
  }

  function mcSetTab(tab) {
    const changed = mcTab !== tab;
    mcTab = tab;
    $$("#mcTabs [role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
    $$("#bnServer [data-tab]").forEach((b) => (b.dataset.tab === tab ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
    document.dispatchEvent(new Event("mcg:tab"));
    $$("#mcDetail [data-tab-body]").forEach((b) => {
      b.hidden = b.dataset.tabBody !== tab;
      if (!b.hidden && changed) enter(b);
    });
    slideBlocks($("#mcDetail"));
    mcTabBlock();
    mcCan();
    if (mcCurrent()) mcStale(mcCurrent());
    if (tab === "plugins" || tab === "backups") mcLoadFiles();
    if (tab === "files" && mcSel) filesOpen();
    mcLoadPlayers(true);
    if (tab === "console") mcPollLog();
    mcSyncUrl();
  }

  // The block behind the open tab slides along.
  function mcTabBlock() {
    const t = $("#mcTabs [aria-selected=true]");
    if (!t.offsetWidth) return;
    Object.assign($("#mcTabs u").style, { width: `${t.offsetWidth}px`, transform: `translateX(${t.offsetLeft}px)` });
  }

  const mcKilled = new Set(); // servers that did not answer Stop and were ended by force (until the next start)

  const mcBusy = (st) => ["stopping", "preparing", "restarting"].includes(st);

  // Start and Stop as one button. "side" also gives a small button to end it earlier.
  function mcActBtn(s) {
    const st = s.state.status;
    const id = esc(s.id);
    if (st === "stopped" || st === "error" || st === "running") fillDone(s.id);
    if (st === "stopped" || st === "error") return `<button type="button" class="btn primary" data-act-mc="start" data-id="${id}">${ic("play", 16)}Start</button>`;
    if (st === "running") return `<button type="button" class="btn danger" data-act-mc="stop" data-id="${id}">${ic("stop", 16)}Stop</button>`;
    const down = st === "stopping";
    const end = mcBusy(st) ? "Force stop" : "Stop";
    return cubeBtn(s.id, down, MC_LABEL[st] || st, s.state.progress)
      + `<button type="button" class="btn sq danger" data-act-mc="${mcBusy(st) ? "force" : "stop"}" data-id="${id}" title="${end}" aria-label="${end}">${ic("x", 16)}</button>`;
  }

  async function mcAct(act, id, btn) {
    if (act === "force" && !await ask(btn, "Force stop?", "The last minutes are not saved.", "Force stop", "Wait")) return;
    const s = mcServers.find((x) => x.id === id);
    if (s && act !== "force") s.state = { ...s.state, status: act === "start" ? "preparing" : "stopping", step: "", progress: 0, stop_at: null };
    fillDone(id);
    mcRenderDetail();
    mcRenderList();
    homeRender();
    await mcAction(async () => {
      if (act === "start") await mcFlushSave(); // start with the newest settings
      await api("POST", `/api/mc/servers/${id}/${act === "start" ? "start" : "stop"}`, act === "start" ? undefined : { force: act === "force" });
    }, view === "minecraft" ? $("#mcAct") : btn);
    homeSchedule();
  }

  function mcNotice(s) {
    const st = s.state.status;
    const moved = s.state.moved;
    if (s.state.killed) mcKilled.add(s.id);
    else if (["preparing", "starting", "running"].includes(st)) mcKilled.delete(s.id);
    if (mcKilled.has(s.id) && ["stopping", "stopped"].includes(st)) return "The server did not answer and was ended by force. The last minutes may be lost.";
    if (st === "stopping" && s.state.stop_at && s.state.now - s.state.stop_at > 30) return `Still saving. It is ended by itself after ${s.state.stop_limit} s.`;
    if (st === "error" && s.state.error) return s.state.error;
    if (s.state.address_problem) return s.state.address_problem;
    if (moved?.now) return "Modal moves this server to another machine. The world is saved, and it is back in 1-2 minutes.";
    if (moved && st !== "stopped") return `Modal moved this server on ${fmtTime(moved.at)}. ${moved.saved ? "The world was saved." : "The last minutes may be lost."}`;
    return "";
  }

  /* While playit is being connected to a running server, the address is a bar that fills up. */
  const mcSwitch = new Set(); // server ids: the choice is just made
  function mcSwitching(s) {
    if (s.address !== "playit" || s.state.status !== "running") return null;
    const step = s.state.playit_step;
    if (step === "test") return ["Testing the address", 0.95];
    if (step === "start") return ["Starting playit", 0.7];
    if (mcSwitch.has(s.id)) return ["Starting playit", 0.25];
    fillDone(`pl:${s.id}`);
    fillDone(`plr:${s.id}`);
    return null;
  }

  function mcRenderDetail(fillForm = false) {
    const s = mcCurrent();
    $("#mcDetail").hidden = !s;
    if (!s) return;
    const st = s.state.status;
    const on = st === "running";
    $("#mcName").textContent = s.name;
    $("#mcIcon").className = `ki ${mcDot(st)}`;
    put($("#mcIcon"), srvIc(s, 22));
    put($("#mcIconSet"), srvIc(s, 22));
    $("#mcDot").className = `dot ${mcDot(st)}`;
    $("#mcDot2").className = `dot dot2 ${mcDot(st)}`;
    words($("#mcState"), (!on && st !== "stopped" && st !== "error" && s.state.step) || MC_LABEL[st] || st);
    put($("#mcAct"), mcActBtn(s));
    const j = st !== "stopped" && st !== "stopping" ? s.state.join : null;
    const addr = j && (j[s.address] || j.modal);
    const sw = mcSwitching(s);
    put($("#mcJoin"), sw ? fillBtn(`pl:${s.id}`, false, ...sw) : addr ? cp(addr) : "");
    $("#mcDetail").dataset.line = on && addr ? "address" : "state"; // the line under the name on a phone
    const note = mcNotice(s);
    if (note) $("#mcNotice").textContent = note;
    show($("#mcNotice"), !!note);

    const pl = s.state.players || [];
    roll($("#mcCount"), `${pl.length}/${s.state.max_players || s.props?.["max-players"] || 20}`);
    put($("#mcPlayers"), faces(s.id, pl, true));
    const use = (sel, share, text) => {
      const box = $(sel);
      words(box.querySelector(".f span:last-child"), share == null ? "-" : text);
      box.querySelector(".bar i").style.transform = `scaleX(${Math.min(1, share || 0)})`;
    };
    const { cpu_used: cpu, mem_used: mem } = on ? s.state : {};
    // The card opens with the server. The bars grow when the first figures are in.
    if (on) use("#mcCpu", cpu == null ? null : cpu / s.cpu, `${Math.min(100, Math.round((cpu / s.cpu) * 100))}%`);
    if (on) use("#mcMem", mem == null ? null : mem / s.ram_mb, `${(mem / 1024).toFixed(1)} of ${s.ram_mb / 1024} GB`);
    show($("#mcUse"), on);
    const idle = on && s.state.idle_min > 0 && !pl.length ? Math.max(0, Math.ceil((s.state.idle_min * 60 - (s.state.now - s.state.last_player_at)) / 60)) : null;
    const fact = (icon, label, value) => `<div class="rowi">${ic(icon)}<span class="dim">${label}</span><span>${esc(value)}</span></div>`;
    put($("#mcFacts"), fact("cube", mcKind(s).name, mcVer(s)) + (on && s.state.ready_at ? fact("clock", "On for", ago(s.state.ready_at)) : "")
      + (idle != null ? fact("moon", "Empty, stops in", `${idle} min`) : "") + '<div class="rowi"><span class="dim">Cost</span><span class="big" data-cost></span></div>');
    const cost = $("#mcFacts [data-cost]");
    if (cost._text !== mcPriceText(s.cost_hour)) cost.textContent = cost._text = mcPriceText(s.cost_hour);
    $("#mcCmd").disabled = !on && st !== "starting";
    mcAddrRender(s);
    mcStale(s);
    mcWakeRender(s);
    mcGateRender(s);
    if (fillForm) mcFillForm(s);
    mcAddWords(s);
    if (!$("#mcTabs u").style.width) mcTabBlock();
    mcCan();
  }

  // Fabric and NeoForge have mods in place of plugins, and Vanilla has nothing to add.
  function mcAddWords(s) {
    const add = mcKind(s).adds;
    const word = add === "mods" ? "Mods" : "Plugins";
    const tabs = $$('[data-tab="plugins"]');
    if (tabs[0].hidden === !add && $("span", tabs[0]).textContent === word) return;
    for (const b of tabs) {
      b.hidden = !add;
      $("span", b).textContent = word;
    }
    $("#mcTrust").textContent = `${word} can read all your servers. Only add ones you trust.${add === "mods" ? " Players may need the same mods." : ""}`;
    if (!add && mcTab === "plugins") mcSetTab("console");
    else mcTabBlock();
  }

  /* ---- the join address in Settings: one row. A click opens the same cards as in "New". */
  function mcAddrRender(s) {
    const a = window.cubby.minecraft.ADDRESSES.find((x) => x.id === (s.address || "modal"));
    const url = { playit: s.playit_address || "Not connected yet", minekube: `${s.minekube_name}${a.example[1]}`, modal: "New address each start" }[a.id];
    const sw = mcSwitching(s);
    put($("#mcAddrRow"), `<button type="button" class="adr" id="mcAddrBtn">${sw ? `<u class="fill"><i data-key="plr:${esc(s.id)}" data-to="${sw[1]}"></i></u>` : ""}${ic(a.icon, 20)}<span><b>${a.name}</b><small class="${sw || a.id === "modal" ? "" : "m"}" data-word="addr:${esc(s.id)}">${esc(sw ? sw[0] : url)}</small></span><i class="chev"></i></button>`);
  }

  // A running server gets playit without a restart. This goes on until playit has its address.
  async function mcPlayitFollow(sid) {
    mcSwitch.add(sid);
    mcRenderDetail();
    for (const end = Date.now() + 120000; Date.now() < end;) {
      const j = await api("POST", `/api/mc/servers/${sid}/playit/check`).catch(() => ({}));
      await mcLoad();
      if (["ready", "off", "bad_key"].includes(j.step)) break;
      await pause(2500);
    }
    // The server tells how far playit is.
    for (let i = 0; i < 80 && mcServers.find((s) => s.id === sid)?.state.playit_step; i++) {
      mcSwitch.delete(sid);
      await pause(900);
      await mcLoad();
    }
    mcSwitch.delete(sid);
    mcRenderDetail();
  }

  // Some settings only work after a restart. The bar stays in sight in Settings until that is done.
  const mcStale = (s) => show($("#mcStale"), mcTab === "settings" && s.state.status === "running" && !!s.state.stale);
  const mcRestartAsk = (s, btn) => ask(btn, `Restart ${s.name}?`, s.state.players?.length ? "The players must join again." : "Nobody is playing now.", "Restart now", "Cancel");

  async function mcRestart(s) {
    fillDone(s.id);
    const all = s.state.stale === "all"; // another machine: a stop and a start
    const now = mcServers.find((x) => x.id === s.id);
    now.state = { ...now.state, status: all ? "stopping" : "starting", step: "Restarting", progress: 0.05, stale: "" };
    mcRenderDetail();
    try {
      await api("POST", `/api/mc/servers/${s.id}/restart`);
    } catch (e) {
      await mcLoad();
      return say($("#mcAct"), e.message, true);
    }
    await mcLoad();
    mcSchedule();
  }

  /* ---- friends link: a page where friends can start this server */
  // A switch that asks before it goes off. It stays on until you say yes, and takes nothing new while it is busy.
  async function flip(sw, title, text, send) {
    const on = sw.checked;
    sw.checked = !on;
    if (sw._busy) return;
    sw._busy = true;
    if (on || await ask(sw, title, text, "Turn off")) {
      sw.checked = on;
      await send(on ? "on" : "off");
    }
    sw._busy = false;
    const s = mcCurrent();
    if (!s) return;
    mcWakeRender(s);
    mcGateRender(s);
  }

  function mcWakeRender(s) {
    const link = s.wake_token ? `${location.origin}/join/${s.wake_token}` : "";
    if (!$("#mcWakeSw")._busy) $("#mcWakeSw").checked = !!link;
    if (link) put($("#mcWakeRow"), `${cp(link, { what: "Link", cls: "btn g" })}<a class="btn sq" href="${esc(link)}" target="_blank" rel="noopener" title="Open" aria-label="Open the friends page">${ic("full", 16)}</a><button type="button" class="btn sq" data-wake="new" title="New link" aria-label="New link">${ic("undo", 16)}</button>`);
    show($("#mcWakeRow"), !!link); // closes with the old link still in it
    mcLookRender(s);
    show($("#mcLook"), !!link);
  }

  /* ---- icon and the look of the friends page. Both are saved on their own, not with the settings form. */
  function mcSaveNow(s, method, path, body) {
    mcSaveQueue = mcSaveQueue.then(async () => {
      const j = await api(method, `/api/mc/servers/${s.id}${path}`, body);
      const i = mcServers.findIndex((x) => x.id === s.id);
      if (i < 0) return;
      mcServers[i] = { ...mcServers[i], ...j.server };
      mcRenderList();
      if (mcSel === s.id) mcRenderDetail();
    });
    const done = mcSaveQueue;
    mcSaveQueue = mcSaveQueue.catch(() => {});
    return done;
  }

  // A smaller copy of a picture. With `square` the middle of it. Gives it as text (base64).
  async function smaller(file, max, { square = false, type = "image/jpeg", most = 1e9 } = {}) {
    const img = await createImageBitmap(file).catch(() => { throw new Error("This browser can't open that picture"); });
    const cut = Math.min(img.width, img.height);
    const [w, h] = square ? [cut, cut] : [img.width, img.height];
    for (let size = max, q = 0.84; ; size *= 0.8, q -= 0.08) {
      const k = Math.min(square ? 9 : 1, size / Math.max(w, h));
      const c = Object.assign(document.createElement("canvas"), { width: Math.round(w * k), height: Math.round(h * k) });
      const g = c.getContext("2d");
      g.imageSmoothingQuality = "high";
      g.drawImage(img, (img.width - w) / 2, (img.height - h) / 2, w, h, 0, 0, c.width, c.height);
      const text = c.toDataURL(type, q).split(",")[1];
      if (text.length * 0.75 < most || size < 300) return text;
    }
  }

  const pickPicture = () => new Promise((done) => {
    const input = $("#mcPicInput");
    input.value = "";
    input.onchange = () => done(input.files[0]);
    input.click();
  });

  async function mcIconPick(at) {
    const s = mcCurrent();
    if (!s) return;
    const tile = (v, html, on, tip) => `<button type="button" class="ki" data-v="${v}" aria-pressed="${on}" ${tip ? `title="${tip}" aria-label="${tip}"` : `aria-label="${v.slice(2) || "cube"}"`}>${html}</button>`;
    const v = await bubble(at, `<div class="ics">${serverIcons.map((n) => tile(`i:${n}`, serverIcon(n, 22), n === (s.icon || ""))).join("")}${tile("own", ic("folder", 20), !!s.icon?.startsWith("own:"), "Your own picture")}</div>`);
    if (!v) return;
    try {
      if (v !== "own") return await mcSaveNow(s, "PATCH", "", { icon: v.slice(2) });
      const file = await pickPicture();
      const png = { square: true, type: "image/png" };
      await mcSaveNow(s, "PUT", "/pic/icon", { image: await smaller(file, 128, png), game: await smaller(file, 64, png) });
    } catch (e) {
      say(at, e.message, true);
    }
  }

  // Drawn once. After that only what is different changes, so typing goes on and the colors fade.
  function mcLookRender(s) {
    const look = s.look || {};
    // Green twice would look the same: "always green" is only there when this Cubby has another theme.
    const mine = document.documentElement.dataset.theme;
    const picks = [["", "Same as Cubby"], ...(mine || look.theme === "cubby" ? [["cubby", "Cubby"]] : []), ...THEMES.slice(1).filter(([id]) => id !== mine || id === look.theme)];
    put($("#mcLookIn"), `<div class="fp" id="mcFp" aria-hidden="true"><div><span class="f"><span class="ki on" id="mcFpIcon"></span><b class="cut" id="mcFpName"></b></span><p class="dim" id="mcFpText"></p><span class="fgo">Start</span></div></div>
      <div class="lth" role="group" aria-label="Colors">${picks.map(([id, name]) => `<button type="button" data-look="${id}" title="${name}" aria-label="${name}"><span class="sw3" ${id ? `data-theme="${id}"` : ""}></span></button>`).join("")}</div>
      <div class="f"><button type="button" class="btn g" data-look-pic="set">${ic("folder", 16)}Background picture</button><button type="button" class="btn sq" id="mcLookOff" data-look-pic="off" title="No picture" aria-label="No picture">${ic("x", 16)}</button></div>
      <input class="in" id="mcLookText" maxlength="120" placeholder="Text for your friends" aria-label="Text for your friends">`);
    mcLookShow(look, s);
  }

  function mcLookShow(look, s) {
    const fp = $("#mcFp"), text = $("#mcLookText");
    if (look.theme) fp.dataset.theme = look.theme;
    else delete fp.dataset.theme;
    fp.classList.toggle("photo", !!look.bg);
    if (look.bg) fp.style.setProperty("--photo", `url(/api/mc/servers/${s.id}/pic/bg?v=${look.bg})`);
    put($("#mcFpIcon"), srvIc(s, 22));
    $("#mcFpName").textContent = s.name;
    for (const b of $$("[data-look]", $("#mcLook"))) b.setAttribute("aria-pressed", String(b.dataset.look === (look.theme || "")));
    if ($("#mcLookOff").hidden !== !look.bg) {
      $("#mcLookOff").hidden = !look.bg;
      if (look.bg && !still && !calm.matches) $("#mcLookOff").animate([{ opacity: 0, transform: "scale(.7)" }, { opacity: 1, transform: "none" }], EASE);
    }
    if (document.activeElement === text && text._sid === s.id) return; // being typed
    text._sid = s.id;
    text.value = look.text || "";
    $("#mcFpText").textContent = look.text || "";
    $("#mcFpText").hidden = !look.text;
  }

  function initLook() {
    let textT = null;
    const look = (body, at) => mcSaveNow(mcCurrent(), "PATCH", "", { look: body }).catch((e) => say(at, e.message, true));
    $("#mcLook").addEventListener("change", (e) => e.stopPropagation());
    $("#mcLook").addEventListener("input", (e) => {
      e.stopPropagation();
      if (e.target.id !== "mcLookText") return;
      const text = e.target.value;
      $("#mcFpText").textContent = text;
      $("#mcFpText").hidden = !text.trim();
      clearTimeout(textT);
      textT = setTimeout(look, 700, { text }, e.target);
    });
    $("#mcLook").addEventListener("click", async (e) => {
      const b = e.target.closest("[data-look], [data-look-pic]");
      const s = mcCurrent();
      if (!b || !s) return;
      if (b.dataset.look != null) {
        mcLookShow({ ...s.look, theme: b.dataset.look }, s); // at once, before it is saved
        return look({ theme: b.dataset.look }, b);
      }
      if (b.dataset.lookPic === "off") return look({ bg: "" }, b);
      const file = await pickPicture();
      work(b, async () => mcSaveNow(s, "PUT", "/pic/bg", { image: await smaller(file, 1600, { most: 800_000 }) }));
    });
    document.addEventListener("click", (e) => {
      const b = e.target.closest("[data-icon]");
      if (b) mcIconPick(b);
    });
  }

  /* ---- join to start: a sleeping listener on Railway starts the server when someone joins */
  // The steps to put the listener on Railway. A one-button setup comes later.
  function mcRailwayHtml(s) {
    const gate = `${location.origin}/api/gate/`;
    const cli = "npx -y @railway/cli";
    const setup = (token) => [`${cli} init --name cubby`, `${cli} add --service minecraft --variables "GATE_URL=${gate}${token}"`,
      `${cli} up --service minecraft`, `${cli} tcp-proxy create --port 25565 --service minecraft`].join("\n");
    const code = (shown, text) => `<code>${esc(shown)}</code>${cp(text, { label: "Copy", what: "Command", cls: "btn sm" })}`;
    return `<ol class="steps">
      <li>In the <span class="m">railway</span> folder of this project, log in (free):${code(`${cli} login`, `${cli} login`)}</li>
      <li>Run these one by one:${code(setup("…"), setup(s.gate_token))}</li>
      <li>On <a class="lnk" href="https://railway.com/dashboard" target="_blank" rel="noopener">Railway</a>, turn on Settings, Deploy, Serverless. Not needed on the Free plan.</li>
      <li>Paste the address from the last command:</li></ol>`;
  }

  function mcGateRender(s) {
    const who = s.gate_who || "anyone";
    const pick = (v, icon, label, tip) => `<label class="op" title="${tip}"><input type="radio" name="gate_who" data-gate-set="who" value="${v}" ${who === v ? "checked" : ""}>${ic(icon)}<b>${label}</b></label>`;
    if (!$("#mcGateSw")._busy) $("#mcGateSw").checked = !!s.gate_token;
    if (s.gate_token) {
      const html = `${s.gate_address ? cp(s.gate_address) : ""}
        <div class="op3" data-slide="gate-who" role="radiogroup" aria-label="Who can start the server">
          ${pick("anyone", "users", "Anyone", "Everyone who knows the address")}${pick("whitelist", "lock", "Whitelist", "The whitelist and operators in the Players tab")}${pick("custom", "gear", "Custom", "Only the players you type")}</div>
        ${who === "custom" ? `<input class="in" data-gate-set="names" value="${esc((s.gate_names || []).join(", "))}" placeholder="Steve, Alex" aria-label="Players who can start it" autocomplete="off" spellcheck="false">` : ""}
        <details ${s.gate_address ? "" : "open"}><summary>Railway setup</summary>${mcRailwayHtml(s)}
          <input class="in" data-gate-set="address" value="${esc(s.gate_address || "")}" placeholder="name.proxy.rlwy.net:12345" aria-label="Address from Railway" autocomplete="off" spellcheck="false"></details>`;
      put($("#mcGateBody"), html);
    }
    show($("#mcGateBody"), !!s.gate_token);
  }

  async function mcGateSend(s, body) {
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/gate`, body);
      const i = mcServers.findIndex((x) => x.id === s.id);
      if (i >= 0) mcServers[i] = { ...mcServers[i], gate_token: undefined, gate_address: undefined, ...j.server };
      mcEdits++;
    } catch (e) {
      $("#mcGateBody")._html = ""; // show the saved values again
      mcRenderDetail();
      return say($("#mcGate .lb"), e.message, true);
    }
    mcRenderDetail();
    if (s.state.status === "running") mcLoad(); // it may need a restart
  }

  async function mcWakeClick(btn, s, action) {
    if (action === "new" && !await ask(btn, "Make a new link?", "The old link stops working.", "New link")) return;
    let bad = "";
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/wake`, { action });
      const now = mcServers.find((x) => x.id === s.id);
      if (now) now.wake_token = j.wake_token || undefined;
      mcEdits++;
    } catch (e) {
      bad = e.message;
    }
    if (mcSel !== s.id) return;
    mcWakeRender(mcCurrent());
    if (action === "new" && !bad) $("#mcWakeRow .cp").animate([{ opacity: 0 }, { opacity: 1 }], { duration: 300 });
    if (bad) say($("#mcWake .lb"), bad, true);
  }

  function mcFillForm(s) {
    const f = $("#mcForm");
    const d = s;
    f.name.value = d.name;
    mcKindShow(d);
    mcLatestText();
    mcLoadVersions();
    mcEnsureVersion(d.version);
    f.version.value = d.version;
    f.ram_mb.value = String(d.ram_mb);
    f.cpu.value = String(Math.round(d.cpu));
    f.cpu_min.value = String(d.cpu_min);
    $$('input[name="mode"]', f).forEach((el) => (el.checked = el.value === d.mode));
    f.idle_min.value = String(d.idle_min);
    f.max_hours.value = String(d.max_hours);
    const p = d.props || {};
    $$("[name^='p.']", f).forEach((el) => {
      const k = el.name.slice(2);
      if (el.type === "checkbox") el.checked = !!p[k];
      else el.value = p[k] ?? "";
    });
    mcFormChanged();
    $("#mcAdv").open = !mcPresetOf(mcSizeOf(f));
  }

  function mcKindShow(s) {
    const sel = $("#mcKindSel");
    if (!sel.options.length) for (const k of MC_KINDS) sel.add(new Option(k.name, k.id));
    sel.value = mcKind(s).id;
    mcFlasks();
  }

  // The flasks next to Kind and Version.
  function mcFlasks() {
    const k = mcKind(mcCurrent());
    put($("#mcKindExp"), k.experimental ? flask(k.experimental) : "");
    put($("#mcVerExp"), window.cubby.isExperimental(k.id, $("#mcVersionSel").value) ? flask() : "");
  }

  // Another kind of server for the same world.
  async function mcKindPick() {
    const s = mcCurrent();
    const sel = $("#mcKindSel");
    const from = mcKind(s), to = MC_KINDS.find((k) => k.id === sel.value);
    if (!s || from === to) return;
    const text = ["Your world gets a backup first.",
      from.adds === "mods" && "Blocks and items of mods disappear.",
      from.adds && from.adds !== to.adds && `Your ${from.adds} stay in Files, but do not work on ${to.name}.`,
      to.id === "folia" && from.adds === "plugins" && "Most plugins do not work on Folia.",
      s.address === "minekube" && window.cubby.minecraft.minekubeProblem(to.id) && "The address changes too: Minekube does not work with it."].filter(Boolean).join(" ");
    if (!await ask(sel, `Change to ${to.name}?`, text, "Change", "Cancel")) return mcKindShow(mcCurrent());
    sel.disabled = true;
    try {
      await mcFlushSave();
      const { server } = await api("PATCH", `/api/mc/servers/${s.id}`, { kind: to.id });
      const i = mcServers.findIndex((x) => x.id === s.id);
      if (i >= 0) mcServers[i] = { ...mcServers[i], ...server };
      await mcLoad(); // the newest version of that kind, and does it need a restart
      if (mcSel === s.id) mcFillForm(mcCurrent());
    } catch (e) {
      if (mcSel === s.id) mcKindShow(mcCurrent());
      say(sel.closest(".lb"), e.message, true);
    }
    sel.disabled = false;
  }

  function mcEnsureVersion(v) {
    const sel = $("#mcVersionSel");
    if (v && !$$("option", sel).some((o) => o.value === v)) sel.add(new Option(v, v));
  }

  const mcSizeOf = (f) => ({
    ram_mb: Number(f.ram_mb.value), cpu: Number(f.cpu.value), cpu_min: Number(f.cpu_min.value),
    mode: f.querySelector('input[name="mode"]:checked')?.value || "flex",
  });
  const mcSizeHtml = (p, mode) => {
    const x = mcPrice({ ...p, mode });
    return `<b>${p.name}</b><span class="f">${ic("users", 15)}${p.players}</span><span class="dim">${x ? `${usd(x.low)}/h` : ""}</span>`;
  };
  const mcPresetOf = (c) => MC_PRESETS.find((p) => p.ram_mb === c.ram_mb && p.cpu === c.cpu && p.cpu_min === c.cpu_min);

  function mcFormChanged(e) {
    const f = $("#mcForm");
    mcFlasks();
    if (Number(f.cpu_min.value) > Number(f.cpu.value)) {
      // Reserved can't be more than max: move the one the user did not touch.
      if (e?.target?.name === "cpu") f.cpu_min.value = f.cpu.value;
      else f.cpu.value = f.cpu_min.value;
    }
    const size = mcSizeOf(f);
    const preset = mcPresetOf(size);
    putPicks($("#mcPresets"), MC_PRESETS.map((p) => `<button type="button" class="op" data-mc-preset="${p.id}" aria-pressed="${p === preset}" title="${p.ram_mb / 1024} GB memory">${mcSizeHtml(p, size.mode)}</button>`).join(""));
  }

  function mcLatestText() {
    const v = mcLatest[mcKind(mcCurrent()).id];
    const o = $("#mcVersionSel").options[0];
    const text = v ? `Latest (${v})` : "Latest";
    if (o.text !== text) o.text = text;
  }

  async function mcLoadVersions(tries = 5) {
    const kind = mcKind(mcCurrent()).id;
    if (mcVersionsFor === kind) return;
    try {
      const j = await window.cubby.loadVersions(kind);
      if (!j.experimental && tries) setTimeout(() => mcLoadVersions(tries - 1), 2500);
      if (mcKind(mcCurrent()).id !== kind || document.activeElement === $("#mcVersionSel") && $("#mcVersionSel").options.length > 2) return;
      const sel = $("#mcVersionSel");
      const cur = sel.value;
      sel.options.length = 1;
      for (const v of j.versions) sel.add(new Option(v + (j.experimental?.includes(v) ? " (experimental)" : ""), v));
      mcEnsureVersion(cur);
      sel.value = cur;
      if (j.experimental) mcVersionsFor = kind;
      mcFlasks();
    } catch (e) {
      /* keep "Latest" only */
    }
  }

  function mcFormData() {
    const f = $("#mcForm");
    const body = {
      name: f.name.value.trim(), version: f.version.value, ...mcSizeOf(f),
      idle_min: Number(f.idle_min.value), max_hours: Number(f.max_hours.value),
      props: {},
    };
    $$("[name^='p.']", f).forEach((el) => {
      const k = el.name.slice(2);
      body.props[k] = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value || 0) : el.value;
    });
    return body;
  }

  let mcLogN = 0;
  let mcLogStop = null;
  let mcPlayersStop = null;
  let mcLogT = null;
  let mcLogOn = false;
  // New lines glide in. It always catches up fast, also when there are many, and stops when you scroll yourself.
  let mcGlide = false;
  let mcFollow = true; // off only when you scroll up yourself, on again at the bottom
  function mcLogDown() {
    const pre = $("#mcConsole");
    const to = () => pre.scrollHeight - pre.clientHeight;
    if (calm.matches || !visible(pre)) return void (pre.scrollTop = to());
    let at = Math.max(pre.scrollTop, to() - pre.clientHeight);
    if (mcGlide) return;
    mcGlide = true;
    let last = performance.now();
    requestAnimationFrame(function step(now) {
      if (!mcGlide) return;
      at = Math.max(at, to() - pre.clientHeight);
      at += (to() - at) * (1 - Math.exp(-13 * Math.min(0.05, Math.max(0, now - last) / 1000)));
      last = now;
      if (to() - at < 0.6) {
        pre.scrollTop = to();
        mcGlide = false;
        return;
      }
      pre.scrollTop = at;
      requestAnimationFrame(step);
    });
  }
  // Only your hand stops the log: the wheel, a finger, the scrollbar or the keys. A click does not.
  function mcLogHand(pre) {
    const room = () => pre.scrollHeight - pre.scrollTop - pre.clientHeight;
    const stop = () => {
      if (pre.scrollHeight <= pre.clientHeight) return;
      mcGlide = false;
      mcFollow = false;
    };
    let touch = 0;
    let held = false;
    let last = 0;
    pre.addEventListener("wheel", (e) => { if (e.deltaY < 0 && !e.ctrlKey) stop(); }, { passive: true });
    pre.addEventListener("touchstart", (e) => { touch = e.touches[0].clientY; }, { passive: true });
    pre.addEventListener("touchmove", (e) => { if (e.touches[0].clientY > touch + 4) stop(); }, { passive: true });
    pre.addEventListener("keydown", (e) => { if (["ArrowUp", "PageUp", "Home"].includes(e.key)) stop(); });
    pre.addEventListener("pointerdown", (e) => { held = e.pointerType === "mouse" && e.offsetX >= pre.clientWidth; }); // the scrollbar
    addEventListener("pointerup", () => { held = false; });
    pre.addEventListener("scroll", () => {
      const up = pre.scrollTop < last;
      last = pre.scrollTop;
      if (held && up) stop();
      if (!mcFollow && !up && room() < 24) mcFollow = true;
    }, { passive: true });
    // Another size of the window, or the tab opens again.
    new ResizeObserver(() => { if (mcFollow && !mcGlide) pre.scrollTop = pre.scrollHeight; }).observe(pre);
  }
  function mcLogAdd(lines, first) {
    const pre = $("#mcConsole");
    const text = lines.map((l) => l[1]).join("\n") + "\n";
    if (first || calm.matches) pre.append(text);
    else {
      const part = document.createElement("span");
      part.textContent = text;
      pre.append(part);
      part.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260, easing: "ease-out" }).onfinish = () => part.replaceWith(text);
    }
    if (pre.childNodes.length > 500 || pre.textContent.length > 300000) pre.textContent = pre.textContent.slice(-200000);
    if (!mcFollow) return;
    if (!first) return mcLogDown();
    pre.scrollTop = pre.scrollHeight;
    if (!calm.matches) pre.animate([{ opacity: 0, transform: "translateY(14px)" }, { opacity: 1, transform: "none" }], { ...EASE, duration: 420 }); // the log comes in like the cards
  }

  // Asks again and again. The server waits with its answer until there is a new line, so you see it at once.
  async function mcPollLog() {
    clearTimeout(mcLogT);
    const n = ++mcLogN;
    mcLogStop?.abort(); // the browser has few connections, so an old question does not keep one
    mcLogStop = new AbortController();
    const s = mcCurrent();
    mcLogOn = !!s && mcTab === "console" && view === "minecraft" && !document.hidden && s.state.status !== "stopped";
    if (!mcLogOn) return;
    if (mcLogFor !== s.id) {
      mcLogFor = s.id;
      mcLogSeq = 0;
      $("#mcConsole").textContent = "";
    }
    let wait = 2000;
    try {
      let j = await api("GET", `/api/mc/servers/${s.id}/log?since=${mcLogSeq}&wait=1`, undefined, undefined, mcLogStop.signal);
      if (n !== mcLogN) return; // asked again in the meantime, or another server is open
      const pre = $("#mcConsole");
      if (mcLogBoot && j.boot !== mcLogBoot) {
        // The server started again: its log starts at 1. Read it from the beginning.
        pre.append("\n--- server started again ---\n");
        if (mcLogSeq) j = await api("GET", `/api/mc/servers/${s.id}/log?since=0`);
        if (n !== mcLogN) return;
      }
      mcLogBoot = j.boot;
      if (j.lines && j.lines.length) {
        mcLogAdd(j.lines, !mcLogSeq);
      }
      mcLogSeq = j.seq;
      if (j.live) wait = 30; // servers started before this existed answer at once
    } catch {
      if (n !== mcLogN) return; /* not answering yet */
    }
    mcLogT = setTimeout(mcPollLog, wait);
  }

  /* ---- players */
  let mcPlayersT = null;

  const mcPl = {}; // server id -> the last answer
  let mcPlayersN = 0;
  // Asks again and again. The server waits with its answer until someone joins or leaves, so you see it at once.
  // A dot on "Players" when someone wants to join.
  const mcAskDot = (s) => $$("[data-tab=players]").forEach((b) => b.toggleAttribute("data-new", s.state.status === "running" && !!mcPl[s.id]?.asked?.length));
  async function mcLoadPlayers(first = false) {
    clearTimeout(mcPlayersT);
    const n = ++mcPlayersN;
    mcPlayersStop?.abort();
    mcPlayersStop = new AbortController();
    const s = mcCurrent();
    if (!s || view !== "minecraft") return;
    mcAskDot(s);
    const list = mcTab === "players";
    if (first && list) mcPl[s.id] ? mcRenderPlayers(mcPl[s.id], s) : put($("#mcPlayerLists"), "");
    let wait = 3000;
    if (!document.hidden && (list || s.state.status === "running")) {
      try {
        const v = !first && mcPl[s.id]?.v;
        const j = await api("GET", `/api/mc/servers/${s.id}/players${v ? `?since=${v}` : ""}`, undefined, undefined, mcPlayersStop.signal);
        if (n !== mcPlayersN) return; // asked again in the meantime
        mcPl[s.id] = j;
        const now = mcCurrent();
        if (j.live && now.state.status === "running" && String(now.state.players) !== String(j.online)) {
          now.state.players = j.online;
          mcRenderDetail();
        }
        mcAskDot(now);
        if (list && ![...mcPlBusy].some((k) => k.startsWith(`${s.id} `))) mcRenderPlayers(j, now); // a button at work draws the list when it is done
        wait = j.v ? 100 : j.live ? 2500 : 6000;
      } catch (e) {
        if (n !== mcPlayersN) return;
        if (list) put($("#mcPlayerLists"), `<p class="note">${esc(e.message)}</p>`);
      }
    }
    mcPlayersT = setTimeout(mcLoadPlayers, wait);
  }
  function mcRenderPlayers(j, s) {
    const on = j.live && s.state.status === "running";
    show($("#mcPlayersHint"), !on);
    $$("#mcPlayerForm button, #mcPlayerForm input").forEach((b) => (b.disabled = !on));
    const busy = (act, name) => (mcPlBusy.has(`${s.id} ${act} ${name}`) ? SPIN : "");
    const btn = (act, name, label, icon, cls = "") => `<button type="button" class="btn sm sq ${cls} ${busy(act, name) && "working"}" data-player="${act}" data-name="${esc(name)}" title="${label}" aria-label="${label} ${esc(name)}" ${on ? "" : "disabled"}>${busy(act, name) || ic(icon, 16)}</button>`;
    const isOp = new Set(j.ops);
    const star = (n) => (isOp.has(n) ? btn("deop", n, "Take operator away from", "star", "lit") : btn("op", n, "Make operator:", "star"));
    const ban = (n) => btn("ban", n, "Ban", "ban", "danger");
    const box = $("#mcPlayerLists");
    const same = !!$('[data-item="card:ask"]', box) === !!j.asked?.length || !box.children.length; // else all cards move to another place
    const list = (key, icon, title, names, row, extra = "") => `<div class="card col" data-item="card:${key}" ${same ? "data-still" : ""} data-grow="pl:${key}"><h2 data-row="${key}">${ic(icon)}<span class="g">${title}</span>${extra}</h2>
      ${names.length ? names.map((n) => `<div class="rowi" data-item="${key}:${esc(n)}" data-row="${key}:${esc(n)}">${faces(`${s.id}:${key}:${n}`, [n])}<span class="g cut">${esc(n)}</span>${row(n)}</div>`).join("") : `<p class="dim small" data-item="${key}:">Nobody</p>`}</div>`;
    const wl = `<input type="checkbox" class="sw" aria-label="Whitelist" ${(mcWl.busy ? mcWl.want : j.whitelist_on) ? "checked" : ""}>`;
    const asked = j.asked || []; // refused by the whitelist
    const html = (asked.length ? list("ask", "users", "Wants to join", asked, (n) => `<button type="button" class="btn sm primary ${busy("allow", n) && "working"}" data-player="allow" data-name="${esc(n)}">${busy("allow", n)}Allow</button>` + btn("refuse", n, "Hide", "x")) : "")
      + list("on", "users", "Online", j.online, (n) => star(n) + btn("kick", n, "Kick", "out") + ban(n))
      + list("wl", "lock", "Whitelist", j.whitelist, (n) => star(n) + ban(n) + btn("whitelist-remove", n, "Remove", "x"), wl)
      + list("op", "star", "Operators", j.ops, (n) => star(n) + ban(n))
      + list("ban", "ban", "Banned", j.banned, (n) => btn("unban", n, "Unban", "undo"));
    put($("#mcPlayerLists"), html);
  }

  // The whitelist switch can be clicked fast: one request at a time, and the last click counts.
  const mcWl = { want: null, busy: false };
  async function mcWhitelist(s, on) {
    mcWl.want = on;
    if (mcWl.busy) return;
    mcWl.busy = true;
    let sent = null;
    try {
      while (sent !== mcWl.want) {
        sent = mcWl.want;
        await api("POST", `/api/mc/servers/${s.id}/players`, { action: sent ? "whitelist-on" : "whitelist-off" });
      }
      await mcLoad();
      if (mcSel === s.id) $('#mcForm [name="p.white-list"]').checked = sent; // the same setting as in the Settings tab
    } catch (e) {
      say($("#mcPlayerLists .sw"), e.message, true);
      $("#mcPlayerLists")._html = ""; // shows the real value again
    }
    mcWl.busy = false;
    mcLoadPlayers(true);
  }

  const mcPlBusy = new Set(); // "server action name": the cube turns in that button, also when the list is drawn again
  async function mcPlayerDo(action, name, s, btn) {
    const row = btn?.dataset.name && btn.closest("[data-row]").dataset.row;
    const say2 = (text, bad) => say((row && $$("#mcPlayerLists [data-row]").find((x) => x.dataset.row === row)) || $("#mcPlayerForm"), text, bad);
    name = (name || "").trim();
    if (!/^[A-Za-z0-9_.]{1,20}$/.test(name)) return say($("#mcPlayerName"), "Type a player name", true);
    if (action === "ban" && !await ask(btn, `Ban ${name}?`, "They can't join until you unban them.", "Ban", "Cancel")) return;
    const send = async () => {
      const [j] = await Promise.all([api("POST", `/api/mc/servers/${s.id}/players`, { action, name }), pause(450)]);
      if (/already|nothing changed|not banned|not whitelisted|^Sent\./i.test(j.text || "")) say2(j.text); // the rest you see in the lists
      if ($("#mcPlayerName").value.trim() === name) $("#mcPlayerName").value = "";
    };
    if (!row) {
      await work(btn || $("#mcPlayerForm [type=submit]"), send);
      return mcLoadPlayers();
    }
    const key = `${s.id} ${action} ${name}`;
    const draw = () => mcSel === s.id && mcTab === "players" && mcPl[s.id] && mcRenderPlayers(mcPl[s.id], mcCurrent());
    if (mcPlBusy.has(key)) return;
    mcPlBusy.add(key);
    draw();
    try {
      await send();
      mcPl[s.id] = await api("GET", `/api/mc/servers/${s.id}/players`); // so the cube stops together with the change
    } catch (e) {
      say2(e.message, true);
    }
    mcPlBusy.delete(key);
    draw();
    mcLoadPlayers();
  }

  /* ---- import a world */
  async function mcImport(file, s) {
    const bad = window.cubby.zipProblem(file);
    if (bad) return say($("#mcImportBtn"), bad, true);
    const note = (text) => { $("#mcImportNote").textContent = text; };
    $("#mcImportBtn").classList.add("working");
    $("#mcImportBtn .i").outerHTML = SPIN;
    try {
      const j = await window.cubby.uploadWorld(file, s.id, {
        onprogress: (percent) => note(`Uploading ${percent}%, keep this page open`),
        onchecking: () => note("Checking the world…"),
      });
      note(`Imported${j.version ? ` (Minecraft ${j.version})` : ""}. Press Restore next to it to use it.`);
    } catch (e) {
      note(`Import failed: ${e.message}`);
    }
    $("#mcImportBtn").classList.remove("working");
    $("#mcImportBtn .spin").outerHTML = ic("folder", 16);
    if (mcSel === s.id) mcLoadFiles();
  }

  /* ---- plugin finder */
  let mcInstalled = new Set();
  let mcUpdates = {}; // file name -> newer version
  let mcUpdatesFor = null;
  let mcFound = [];
  let mcFoundFor = null;

  // The loading cube grows in, and fades away under what was found.
  function mcFoundPut(html) {
    const list = $("#mcFound");
    const old = $(".find", list);
    const busy = html.includes('class="find"');
    if (busy && old) return;
    list._grown ||= visible(list.parentElement); // also the first time it grows from nothing
    moving(list, () => {
      list.innerHTML = html;
      if (old) { old.classList.add("gone"); list.append(old); }
    });
    if (calm.matches) return void old?.remove();
    if (busy) $(".find", list).animate([{ opacity: 0, transform: "scale(.7)" }, { opacity: 1, transform: "none" }], EASE);
    if (old) old.animate([{ opacity: 1 }, { opacity: 0, transform: "scale(.8)" }], { duration: 220, fill: "forwards" }).onfinish = () => old.remove();
  }
  function mcFindIcon(btn, html) {
    btn.innerHTML = html;
    if (!calm.matches) btn.firstElementChild?.animate([{ opacity: 0, transform: "scale(.6)" }, { opacity: 1, transform: "none" }], { duration: 200, easing: "ease-out" });
  }
  async function mcFind() {
    const s = mcCurrent();
    if (!s) return;
    const list = $("#mcFound");
    const btn = $("#mcFindForm button");
    btn._icon ??= btn.innerHTML;
    mcFindIcon(btn, SPIN);
    if (mcFoundFor !== s.id || !mcFound.length) mcFoundPut('<li class="find"><cube-load size="28"></cube-load></li>');
    else list.classList.add("old");
    mcFoundFor = s.id;
    try {
      const q = $("#mcFindText").value.trim();
      const j = await api("GET", `/api/mc/servers/${s.id}/plugins/search?q=${encodeURIComponent(q)}`);
      if (mcSel !== s.id) return;
      mcFound = j.results;
      mcRenderFound(j.version, true);
    } catch (e) {
      mcFound = [];
      mcFoundPut(`<li class="dim">${esc(e.message)}</li>`);
    } finally {
      list.classList.remove("old");
      mcFindIcon(btn, btn._icon);
    }
  }

  function mcRenderFound(version = "", fresh = false) {
    if (!mcFound.length) {
      if (version) mcFoundPut(`<li class="dim">Nothing for Minecraft ${esc(version)}</li>`);
      return;
    }
    const big = new Intl.NumberFormat("en", { notation: "compact" });
    mcFoundPut(mcFound.map((p, i) => `<li data-row="find:${esc(p.id)}" ${fresh ? `class="in-row" style="animation-delay:${Math.min(i, 14) * 0.035}s"` : ""}>
      <span class="g" title="${esc(p.about)}"><a href="https://modrinth.com/project/${esc(p.slug)}" target="_blank" rel="noopener">${esc(p.title)}</a><small>${esc(p.about)}</small></span>
      <span class="dim small" title="Downloads">${big.format(p.downloads)}</span>
      ${mcInstalled.has(p.id) ? `<span class="tag ok ${mcJustIn === p.id ? "new" : ""}" title="Installed">${ic("check", 16)}</span>` : mcAdding.has(p.id) ? `<span class="btn sm sq working">${SPIN}</span>` : `<button type="button" class="btn sm sq" data-plugin-install="${esc(p.id)}" title="Install" aria-label="Install ${esc(p.title)}">${ic("plus", 16)}</button>`}</li>`).join(""));
  }

  let mcJustIn = ""; // its check mark pops in

  /* A plugin that is being added has a row that fills up. A file that is being deleted has the red light. */
  const mcAdding = new Map(); // plugin id or file name -> { name, done }
  const mcGone = new Set(); // "plugins/file" or "backups/file"
  let mcFiles = null; // the last lists, with "sid" and "stopped"
  const pause = (ms) => new Promise((done) => setTimeout(done, ms));

  async function mcAdd(items, s, send) {
    for (const [id, name] of items) mcAdding.set(id, { name });
    mcFilesRender();
    mcRenderFound();
    let bad = "";
    try {
      await Promise.all([send(), pause(700)]);
      for (const [id] of items) mcAdding.get(id).done = true;
      mcFilesRender();
      await pause(500);
    } catch (e) {
      bad = e.message;
    }
    if (!bad) await mcLoadFiles(true);
    for (const [id] of items) mcAdding.delete(id);
    mcFilesRender();
    mcRenderFound();
    return bad;
  }

  async function mcInstall(btn, s) {
    const id = btn.dataset.pluginInstall;
    if (mcAdding.has(id)) return;
    const from = btn.closest("[data-row]").dataset.row;
    const name = mcFound.find((p) => p.id === id)?.title || mcFiles?.plugins.find((p) => p.id === id)?.title || "";
    const bad = await mcAdd([[id, name]], s, async () => {
      await api("POST", `/api/mc/servers/${s.id}/plugins/install`, { id });
      mcUpdates = {};
      mcJustIn = id;
    });
    mcJustIn = "";
    const row = (key) => $$("#mcPlugins [data-row], #mcFound [data-row]").find((x) => x.dataset.row === key);
    if (bad) say(row(from), bad, true);
    else if (s.state.status !== "stopped") say(row(`plug:${id}`), "Works from the next start");
  }

  async function mcRemove(path, s) {
    mcGone.add(path);
    mcFilesRender();
    const [kind, name] = path.split("/");
    let bad = "";
    try {
      await Promise.all([api("DELETE", `/api/mc/servers/${s.id}/${kind}/${encodeURIComponent(name)}`), pause(900)]);
      if (mcFiles?.sid === s.id) mcFiles[kind] = mcFiles[kind].filter((x) => x.name !== name);
    } catch (e) {
      bad = e.message;
    }
    mcGone.delete(path);
    mcFilesRender();
    if (bad) say($$("[data-mc-del]").find((x) => x.dataset.mcDel === path), bad, true);
    else setTimeout(mcLoadFiles, 400);
  }

  // The first time there is something to show: the space opens and the lines fade in.
  function putFirst(el, html) {
    const first = !el._html && visible(el) && !calm.matches;
    const from = el.offsetHeight;
    put(el, html);
    if (!first) return;
    el._tween?.cancel();
    tween(el, "height", from, el.offsetHeight);
    [...el.children].forEach((x, i) => x.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { ...EASE, duration: 350, delay: Math.min(i, 10) * 30, fill: "backwards" }));
  }

  function mcFilesRender() {
    const s = mcCurrent();
    if (!s || mcFiles?.sid !== s.id) return;
    const { plugins, backups } = mcFiles;
    const stopped = s.state.status === "stopped";
    const li = (key, path, body) => `<li data-item="${esc(key)}" data-row="${esc(key)}" ${mcGone.has(path) ? 'class="deleting" inert' : ""}>${body}${mcGone.has(path) ? '<u class="sweep"></u>' : ""}</li>`;
    putFirst($("#mcBackups"), backups.map((b) => li(`back:${b.name}`, `backups/${b.name}`, `${ic("clock")}
          <span class="g" title="${esc(b.name)}">${esc(b.name.replace(/\.zip$/, ""))}</span><span class="dim small">${fmtSize(b.size)}</span>
          <button type="button" class="btn sm sq" data-mc-restore="${esc(b.name)}" title="${stopped ? "Restore" : "Restore: stop the server first"}" aria-label="Restore" ${stopped ? "" : "disabled"}>${ic("undo", 16)}</button>
          <a class="btn sm sq" href="/api/mc/servers/${esc(s.id)}/backups/${encodeURIComponent(b.name)}" download title="Download" aria-label="Download">${ic("save", 16)}</a>
          <button type="button" class="btn sm sq danger" data-mc-del="backups/${esc(b.name)}" title="Delete" aria-label="Delete backup">${ic("x", 16)}</button>`)).join("") || '<li class="dim" data-item="none">None yet</li>');
    const fill = (id) => { const a = mcAdding.get(id); return a ? `<u class="fill ${a.done ? "end" : ""}"><i data-key="plug:${esc(id)}" data-to="${a.done ? 1 : 0.9}"></i></u>` : ""; };
    const have = new Set(plugins.flatMap((p) => [p.id, p.name]));
    putFirst($("#mcPlugins"), plugins.map((p) => li(`plug:${p.id || p.name}`, `plugins/${p.name}`, `${fill(p.id || p.name)}${ic("plug")}
          <span class="g">${p.title ? `<a href="https://modrinth.com/project/${esc(p.slug)}" target="_blank" rel="noopener">${esc(p.title)}</a>` : esc(p.name)}</span>
          <span class="dim small">${esc(p.version || fmtSize(p.size))}</span>
          ${mcUpdates[p.name] && mcUpdatesFor === s.id && !mcAdding.has(p.id) ? `<button type="button" class="btn sm primary" data-plugin-install="${esc(p.id)}">Update to ${esc(mcUpdates[p.name])}</button>` : ""}
          <button type="button" class="btn sm sq danger" data-mc-del="plugins/${esc(p.name)}" title="Delete" aria-label="Delete plugin">${ic("x", 16)}</button>`)).join("")
      + [...mcAdding].filter(([id]) => !have.has(id)).map(([id, a]) => li(`plug:${id}`, "", `${fill(id)}${ic("plug")}<span class="g">${esc(a.name)}</span>`)).join("") || '<li class="dim" data-item="none">None yet</li>');
    if (!mcAdding.size) for (const k of Object.keys(fillAt)) if (k.startsWith("plug:")) delete fillAt[k];
  }

  async function mcCheckUpdates(btn, s) {
    let none = [];
    let version = "";
    await work(btn, async () => {
      const j = await api("GET", `/api/mc/servers/${s.id}/plugins/updates`);
      mcUpdatesFor = s.id;
      mcUpdates = Object.fromEntries(j.plugins.filter((p) => p.update).map((p) => [p.file, p.new]));
      none = j.plugins.filter((p) => !p.new).map((p) => p.title);
      version = j.version;
    });
    if (none.length) say(btn, `Not made for Minecraft ${version}: ${none.join(", ")}`, true);
    mcLoadFiles();
  }

  /* ---- backups: the button shows how far it is */
  const mcBackups = {}; // server id -> percent
  function mcBackupRender() {
    const n = mcBackups[mcSel];
    const btn = $("#mcBackupBtn");
    btn.disabled = n > 0;
    put(btn, n ? `${SPIN}${n}%` : mcBackups[mcSel] === 0 ? `<span class="tick">${ic("check", 16)}</span>Done` : `${ic("plus", 16)}Back up now`);
    show($("#mcBackupBar"), n > 0);
    if (n) $("#mcBackupBar i").style.transform = `scaleX(${n / 100})`;
  }

  // Follows a backup until it is done, also one that was started before a refresh.
  async function mcBackupWatch(sid, mine = false) {
    if (mcBackups[sid] && !mine) return;
    let j = {};
    for (let tries = 0; ;) {
      try {
        j = await api("GET", `/api/mc/servers/${sid}/backup`);
        tries = 0;
      } catch (e) {
        if (++tries < 5) { await new Promise((r) => setTimeout(r, 2000)); continue; }
        j = { percent: null, error: e.message };
      }
      if (!j.percent) break;
      mine = true;
      mcBackups[sid] = j.percent;
      mcBackupRender();
      await new Promise((r) => setTimeout(r, 1000));
    }
    if (!mine) return;
    if (j.error) delete mcBackups[sid];
    else mcBackups[sid] = 0;
    mcBackupRender();
    if (j.error && mcSel === sid) say($("#mcBackupBtn"), j.error, true);
    if (mcSel === sid) mcLoadFiles();
    setTimeout(() => { if (mcBackups[sid] === 0) { delete mcBackups[sid]; mcBackupRender(); } }, 1800);
  }

  async function mcBackup(s) {
    mcBackups[s.id] = 1;
    mcBackupRender();
    try {
      await api("POST", `/api/mc/servers/${s.id}/backup`);
    } catch (e) {
      delete mcBackups[s.id];
      mcBackupRender();
      return say($("#mcBackupBtn"), e.message, true);
    }
    mcBackupWatch(s.id, true);
  }

  async function mcLoadFiles(quiet = false) {
    const s = mcCurrent();
    if (!s) return;
    try {
      const j = await api("GET", `/api/mc/servers/${s.id}/files`);
      if (mcSel !== s.id) return;
      mcFiles = { sid: s.id, plugins: j.plugins, backups: j.backups };
      mcInstalled = new Set(j.plugins.map((p) => p.id).filter(Boolean));
      if (quiet === true) return;
      mcFilesRender();
      if (mcFoundFor !== s.id) mcFind();
      else mcRenderFound();
      mcBackupRender();
      if (mcTab === "backups" && mcBackups[s.id] == null) mcBackupWatch(s.id);
    } catch (e) {
      put($(mcTab === "plugins" ? "#mcPlugins" : "#mcBackups"), `<li class="warn">${esc(e.message)}</li>`);
    }
  }

  function mcSchedule() {
    clearTimeout(mcPollT);
    if (view !== "minecraft" || document.hidden) return;
    const busy = mcServers.some((s) => !["stopped", "running"].includes(s.state.status));
    mcPollT = setTimeout(async () => {
      await Promise.all([mcLoad(), winLoad()]);
      if (!mcLogOn) mcPollLog();
      mcSchedule();
    }, busy ? 2000 : 4000);
  }

  async function mcAction(fn, at) {
    try {
      await fn();
    } catch (e) {
      say(at, e.message, true);
    }
    await mcLoad();
    mcSchedule();
  }

  function initMinecraft() {
    mcLogHand($("#mcConsole"));
    addEventListener("resize", mcTabBlock);
    $("#bnServer").addEventListener("click", (e) => {
      const t = e.target.closest("[data-tab]");
      if (!t) return;
      if (t.dataset.tab === mcTab) return;
      $(".main").scrollTop = 0;
      mcSetTab(t.dataset.tab);
    });
    document.fonts?.ready.then(mcTabBlock);
    initLook();
    // Saved on its own, not with the rest of the settings form.
    $("#mcWake").addEventListener("input", (e) => e.stopPropagation());
    $("#mcWake").addEventListener("change", (e) => {
      e.stopPropagation();
      const s = mcCurrent();
      if (s) flip(e.target, "Turn the friends link off?", "The old link stops working.", (action) => mcWakeClick(e.target, s, action));
    });
    $("#mcPlayerLists").addEventListener("change", (e) => mcCurrent() && mcWhitelist(mcCurrent(), e.target.checked));
    // Works on every page: address buttons, Start and Stop.
    document.addEventListener("click", (e) => {
      const t = e.target.closest("[data-copy], [data-act-mc]");
      if (!t) return;
      if (t.dataset.copy) copy(t.dataset.copy, t.dataset.copyWhat || "Address", t);
      else mcAct(t.dataset.actMc, t.dataset.id, t);
    });
    $("#mcGate").addEventListener("input", (e) => e.stopPropagation());
    $("#mcGate").addEventListener("change", (e) => {
      e.stopPropagation();
      const s = mcCurrent();
      if (s && e.target.id === "mcGateSw") return void flip(e.target, "Turn join to start off?", "The Railway address stops working.", (action) => mcGateSend(s, { action }));
      if (s && e.target.dataset.gateSet) mcGateSend(s, { [e.target.dataset.gateSet]: e.target.value });
    });
    $("#viewMinecraft").addEventListener("click", async (e) => {
      const t = e.target.closest("button, a");
      if (!t) return;
      if (t.dataset.tab) return void (t.dataset.tab !== mcTab && mcSetTab(t.dataset.tab));
      if (t.dataset.mcPreset) {
        const p = MC_PRESETS.find((x) => x.id === t.dataset.mcPreset);
        const f = $("#mcForm");
        for (const k of ["ram_mb", "cpu", "cpu_min"]) f[k].value = String(p[k]);
        mcFormChanged();
        mcQueueSave(300);
        if (p.id === "huge" && !$("#mcAdv").open) $("#mcAdv summary").click();
        return $(`[data-mc-preset="${p.id}"]`).focus();
      }
      const s = mcCurrent();
      if (!s) return;
      if (t.dataset.player && t.type !== "submit") return mcPlayerDo(t.dataset.player, t.dataset.name || $("#mcPlayerName").value, s, t);
      if (t.dataset.pluginInstall) return mcInstall(t, s);
      if (t.id === "mcPluginUpdates") return mcCheckUpdates(t, s);
      if (t.dataset.wake) return mcWakeClick(t, s, t.dataset.wake);
      if (t.id === "mcAddrBtn") return window.cubby.changeAddress(s);
      if (t.id === "mcRestartBtn") {
        if (!await mcRestartAsk(s, t)) return;
        await mcFlushSave();
        return mcRestart(mcCurrent());
      }
      if (t.id === "mcWorldBtn" || t.id === "mcResetBtn") return mcReset(t, s, t.id === "mcResetBtn");
      if (t.id === "mcDeleteBtn") {
        if (!await ask(t, `Delete ${s.name}?`, "World, plugins and backups are gone for good.", "Delete")) return;
        mcDirty = null;
        mcSel = null;
        go("home");
        return mcDelete(s);
      }
      if (t.id === "mcBackupBtn") {
        return mcBackup(s);
      }
      if (t.dataset.mcRestore) {
        if (!await ask(t, "Restore this backup?", "It replaces the current world.", "Restore", "Cancel")) return;
        return work(t, () => api("POST", `/api/mc/servers/${s.id}/backups/${encodeURIComponent(t.dataset.mcRestore)}/restore`));
      }
      if (t.dataset.mcDel) {
        const name = t.dataset.mcDel.split("/")[1];
        if (!await ask(t, "Delete this file?", name, "Delete")) return;
        return mcRemove(t.dataset.mcDel, s);
      }
    });

    $("#mcForm").addEventListener("change", (e) => {
      if (e.target.id === "mcKindSel") return void mcKindPick();
      mcFormChanged(e);
      mcQueueSave(300);
      if (e.target.name === "p.white-list" && mcCurrent()?.state.status === "running") mcWhitelist(mcCurrent(), e.target.checked); // works at once
    });
    $("#mcForm").addEventListener("input", (e) => { if (/^(text|password|number)$/.test(e.target.type)) mcQueueSave(1000); });
    document.addEventListener("visibilitychange", () => { if (document.hidden) mcFlushSave(); });
    $("#mcForm").addEventListener("focusin", (e) => { if (e.target.name === "version") mcLoadVersions(); });
    $("#mcForm").addEventListener("submit", (e) => {
      e.preventDefault();
      mcFlushSave(); // Enter key
    });

    $("#mcCmdForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const s = mcCurrent();
      const cmd = $("#mcCmd").value.trim().replace(/^\//, "");
      if (!s || !cmd) return;
      $("#mcCmd").value = "";
      try {
        await api("POST", `/api/mc/servers/${s.id}/cmd`, { cmd });
      } catch (err) {
        say($("#mcCmd"), err.message, true);
      }
    });

    $("#mcPlayerForm").addEventListener("submit", (e) => {
      e.preventDefault();
      if (mcCurrent()) mcPlayerDo("whitelist-add", $("#mcPlayerName").value, mcCurrent());
    });

    $("#mcFindForm").addEventListener("submit", (e) => { e.preventDefault(); mcFind(); });

    $("#mcImportInput").addEventListener("change", (e) => {
      const file = e.target.files[0];
      e.target.value = "";
      if (file && mcCurrent()) mcImport(file, mcCurrent());
    });

    $("#mcPluginInput").addEventListener("change", async (e) => {
      const s = mcCurrent();
      const files = Array.from(e.target.files || []);
      e.target.value = "";
      if (!s || !files.length) return;
      const btn = $("#mcPluginInput").parentNode;
      const big = files.find((f) => f.size > 64 * 1024 * 1024);
      if (big) return say(btn, `${big.name} is larger than 64 MB`, true);
      const bad = await mcAdd(files.map((f) => [f.name, f.name]), s, async () => {
        for (const f of files) await api("PUT", `/api/mc/servers/${s.id}/plugins/${encodeURIComponent(f.name)}`, undefined, f);
      });
      if (bad) say(btn, bad, true);
      else if (s.state.status !== "stopped") say(btn, "Works from the next start");
    });
  }

  /* =================================================================== Windows VPS */
  const WIN_FORCE_AFTER = 60000;
  let winStopAt = 0; // when Stop was pressed (or first seen saving)
  const WIN_LABEL = { stopped: "Off", starting: "Starting", running: "Running", saving: "Stopping", error: "Error" };
  let win = null;
  let winSize = localStorage.getItem("mcg_win_size") || "s";
  let winPollT = null;
  let winFrameOn = false;

  async function winLoad() {
    try {
      const j = await api("GET", "/api/win/status");
      win = j.state;
      winReal = true;
      winRender();
      homeRender();
      seenReal();
    } catch (e) {
      $("#winState").textContent = e.message;
      winReal = true;
      seenReal();
    }
  }

  // Stop shows up as "Force stop" only when saving takes too long.
  function winIsStopping() {
    if (!win || win.status === "stopped" || win.status === "error") winStopAt = 0;
    else if (win.status === "saving" && !winStopAt) winStopAt = Date.now();
    return !!winStopAt;
  }

  function winActBtn() {
    const st = win.status;
    const down = winIsStopping();
    if (st !== "starting" && !down) fillDone("win");
    if (st === "stopped" || st === "error") return `<button type="button" class="btn primary" data-win="start">${ic("play", 16)}Start</button>`;
    if (st === "running" && !down) return `<button type="button" class="btn danger" data-win="stop">${ic("stop", 16)}Stop</button>`;
    const x = (act, label) => `<button type="button" class="btn sq danger" data-win="${act}" title="${label}" aria-label="${label}">${ic("x", 16)}</button>`;
    return cubeBtn("win", down, down ? "Stopping" : "Starting", down && st !== "saving" ? 0 : win.progress)
      + (!down ? x("stop", "Stop") : Date.now() - winStopAt > WIN_FORCE_AFTER ? x("force", "Force stop") : "");
  }

  function winRender() {
    if (!win) return;
    const st = win.status;
    const off = st === "stopped" || st === "error";
    const dot = { stopped: "", error: "bad", running: "on" }[st] ?? "busy";
    $("#winDot").className = $("#navWinDot").className = `dot ${dot}`;
    $("#winIcon").className = `ki ${dot}`;
    put($("#winAct"), winActBtn());

    const sizes = win.sizes || {};
    putPicks($("#winSizes"), Object.entries(sizes).map(([k, v]) => `<button type="button" class="op" data-size="${k}" aria-pressed="${k === winSize}" ${off ? "" : "disabled"}><b>${esc(v.label)}</b><span class="dim">${mcPriceText(v.cost_hour)}</span></button>`).join(""));

    const frame = $("#winFrame");
    const showFrame = st === "running" && view === "windows" && winReal;
    if (showFrame && !winFrameOn) {
      frame.src = "/win/view?embed=1";
      fade(frame, true);
      winFrameOn = true;
    } else if (!showFrame && winFrameOn) {
      fade(frame, false, () => { if (!winFrameOn) frame.src = "about:blank"; });
      winFrameOn = false;
    }
    fade($("#winOff"), st !== "running");
    if (st !== "running") words($("#winLabel"), st === "starting" ? win.step || "Starting" : st === "saving" ? "Saving your files" : st === "error" ? win.error || "Windows failed to start" : "Off");
    $("#winPopout").hidden = st !== "running";
    show($("#winAny"), st === "starting" && !!win.ask);

    const rdp = win.rdp ? `${win.rdp[0]}:${win.rdp[1]}` : "";
    put($("#winRdp"), rdp ? cp(rdp) : '<p class="dim small">Shown when Windows is on</p>');
    show($("#winRdpFile"), !!rdp);

    // What the switch does now.
    const stay = $("#winFastSw").checked;
    const place = stay ? "the US" : /^eu/.test(win.region || "") ? "Europe" : /^us/.test(win.region || "") ? "the US" : win.region;
    const hint = (icon, t) => `<span class="f">${ic(icon, 14)}${esc(t)}</span>`;
    put($("#winFastNote"), `<div data-pane="fast" data-n="${stay ? 1 : 0}"><div class="hint">${stay ? hint("play", "Starts faster") : hint("x", "Apps close when it stops")}${place ? hint("eye", `Runs in ${place}`) : ""}</div></div>`);
    const fast = $("#winFastSw").checked;
    let disk = "No saved files";
    if (win.disk) {
      disk = `Saved ${fmtTime(win.disk.saved_at)}`;
      const memLeft = win.disk.mem_expires ? win.disk.mem_expires - Date.now() / 1000 : 0;
      if (fast && memLeft > 12 * 3600) disk += win.disk.mem_size === winSize ? `, open apps until ${fmtTime(win.disk.mem_expires - 12 * 3600)}` : ". Pick the same size to get your open apps back";
    }
    words($("#winDiskText"), disk);
    $("#winResetBtn").disabled = !win.disk || st !== "stopped";
    $$("#winKeepSw, #winFastSw").forEach((b) => (b.disabled = !off));

    let state = WIN_LABEL[st] || st;
    if (st === "running") {
      if (win.ready_at) state += `, on for ${ago(win.ready_at)}`;
      const idle = win.idle_min > 0 && win.last_active_at ? win.idle_min * 60 - (Date.now() / 1000 - win.last_active_at) : Infinity;
      const max = win.max_hours && win.started_at ? win.started_at + win.max_hours * 3600 - Date.now() / 1000 : Infinity;
      if (idle < win.idle_min * 60 - 60) state += `, unused, stops in ${Math.max(0, Math.ceil(idle / 60))} min`;
      else if (max < 3600) state += `, stops in ${Math.max(0, Math.round(max / 60))} min`;
    }
    words($("#winState"), state);
  }

  function winSchedule() {
    clearTimeout(winPollT);
    if (view !== "windows" || document.hidden) return;
    const busy = win && (win.status === "starting" || win.status === "saving" || winStopAt);
    winPollT = setTimeout(async () => {
      await Promise.all([winLoad(), mcLoad()]);
      winSchedule();
    }, busy ? 1500 : 5000);
  }

  async function winStart() {
    try {
      const keep = $("#winKeepSw").checked;
      const fast = $("#winFastSw").checked;
      win = { ...win, status: "starting", step: "", progress: 0 };
      winRender();
      homeRender();
      const j = await api("POST", "/api/win/start", {
        size: winSize, idle_min: Number($("#winIdle").value), max_hours: Number($("#winMaxH").value),
        keep_disk: keep, fast_resume: fast,
      });
      win = { ...win, ...j.state };
      winRender();
    } catch (e) {
      say($("#winAct"), e.message, true);
    }
    await winLoad();
    winSchedule();
  }

  async function winStop(force = false, btn = null) {
    if (force && !await ask(btn, "Force stop?", "Files that are being saved are lost.", "Force stop", "Wait")) return;
    winStopAt ||= Date.now();
    winRender();
    homeRender();
    try {
      await api("POST", "/api/win/stop", { force });
    } catch (e) {
      winStopAt = 0;
      say($("#winAct"), e.message, true);
    }
    await winLoad();
    winSchedule();
  }

  function initWindows() {
    document.addEventListener("click", (e) => {
      const act = e.target.closest("[data-win]")?.dataset.win;
      if (act === "start") winStart();
      else if (act) winStop(act === "force", e.target.closest("[data-win]"));
    });
    $("#winSizes").addEventListener("click", (e) => {
      const b = e.target.closest("[data-size]");
      if (!b || b.disabled) return;
      winSize = b.dataset.size;
      localStorage.setItem("mcg_win_size", winSize);
      winRender();
    });
    for (const [id, key] of [["#winKeepSw", "mcg_win_keep"], ["#winFastSw", "mcg_win_fast"]]) {
      const sw = $(id);
      if (localStorage.getItem(key)) sw.checked = localStorage.getItem(key) === "1";
      sw.addEventListener("change", () => {
        // Open apps need the saved files: the two switches go together.
        if (id === "#winFastSw" && sw.checked) $("#winKeepSw").checked = true;
        if (id === "#winKeepSw" && !sw.checked) $("#winFastSw").checked = false;
        localStorage.setItem("mcg_win_keep", $("#winKeepSw").checked ? "1" : "0");
        localStorage.setItem("mcg_win_fast", $("#winFastSw").checked ? "1" : "0");
        winRender();
      });
    }
    if (!$("#winKeepSw").checked) $("#winFastSw").checked = false;
    for (const [id, key] of [["#winIdle", "mcg_win_idle"], ["#winMaxH", "mcg_win_maxh"]]) {
      const el = $(id);
      if (localStorage.getItem(key)) el.value = localStorage.getItem(key);
      el.addEventListener("change", () => localStorage.setItem(key, el.value));
    }
    $("#winCopyPw").addEventListener("click", async () => {
      try {
        const j = await api("GET", "/api/win/creds");
        if (!j.password) return say($("#winCopyPw"), "Made at the first start");
        copy(j.password, "Password", $("#winCopyPw"));
      } catch (e) {
        say($("#winCopyPw"), e.message, true);
      }
    });
    $("#winAny").addEventListener("click", async () => {
      if (await work($("#winAny"), () => api("POST", "/api/win/anywhere"))) winLoad();
    });
    $("#winPopout").addEventListener("click", () => window.open("/win/view", "_blank", "noopener"));
    $("#winResetBtn").addEventListener("click", async () => {
      if (!await ask($("#winResetBtn"), "Start with a clean Windows?", "All your apps and files on it are deleted.", "Delete")) return;
      await work($("#winResetBtn"), () => api("POST", "/api/win/reset"));
      winLoad();
    });
  }

  /* =================================================================== Files */
  const files = { path: null, seen: {}, up: new Map(), gone: new Set(), at: {}, shown: null }; // seen: folder -> its items, so a folder you know opens at once
  const filesFromUrl = () => location.hash.slice(1).split("/").slice(1).map(decodeURIComponent).join("/");
  const filesApi = (path) => `/api/files?path=${encodeURIComponent(path)}`;
  // The same list is on the Files page, and in the Files tab of a server. There it starts in the folder of that server.
  const filesRoot = () => (view === "minecraft" && mcTab === "files" && mcSel ? `servers/${mcSel}` : "");
  const filesHere = () => view === "files" || !!filesRoot();
  const filesIn = () => { // the folder that is open in the tab. A folder of another server is not
    const root = `servers/${mcSel}`;
    return `${files.path}/`.startsWith(`${root}/`) ? files.path : root;
  };
  const filesUrl = (path) => {
    const way = path.split("/").filter(Boolean).map(encodeURIComponent);
    if (filesRoot()) return `#minecraft/${[mcSel, "files", ...way.slice(2)].join("/")}`;
    return `#${["files", ...way].join("/")}`;
  };
  function filesOpen() {
    const home = filesRoot() ? $("#mcFilesTab") : $("#viewFiles .fillv");
    if ($("#filesPath").closest(".head").parentNode !== home) drawStill(() => home.append($("#filesPath").closest(".head"), $("#filesBox")));
    return filesLoad(filesRoot() ? filesIn() : filesFromUrl());
  }
  const inFolder = (path, name) => (path ? `${path}/${name}` : name);

  function filesRender() {
    const { path } = files;
    if (path == null || !filesHere()) return;
    const root = filesRoot();
    const old = files.shown?.root === root ? files.shown.path : null; // the folder that is on the screen now
    const fresh = old !== path;
    const box = $("#filesBox");
    if (fresh && old != null && !files.seen[path] && ![...files.up.values()].some((u) => u.folder === path)) {
      // The old folder stays until the new one is there. The cube turns in the row that you pressed.
      const icon = $$("#filesList [data-row]").find((r) => r.dataset.row === path)?.querySelector(".open > .i");
      if (icon) icon.outerHTML = SPIN;
      return;
    }
    const slide = fresh && old != null && !still && !calm.matches && visible(box);
    const deeper = path.length > (old ?? "").length ? 1 : -1;
    const kept = (path ? path.split("/").length - (root ? 2 : 0) : 0) * 2 + 1; // names and arrows of the new path
    const crumbs = $("#filesPath").children.length;
    if (slide) {
      files.at[old] = box.scrollTop;
      ghostOut($("#filesList").firstElementChild, box, -deeper * 40);
      for (const c of [...$("#filesPath").children].slice(kept)) ghostOut(c, $("#filesPath"), 0);
    }
    const parts = path ? path.split("/") : [];
    // A folder of a server has the name and the icon of that server.
    const server = (at) => (/^servers\/[^/]+$/.test(at) ? mcServers.find((s) => s.id === at.slice(8)) : null);
    const crumb = (at, name) => `<button type="button" data-folder="${esc(at)}" class="cut" ${at === path ? 'aria-current="page"' : ""}>${esc((at !== root && server(at)?.name) || name)}</button>`;
    put($("#filesPath"), [crumb(root, "Files"), ...parts.map((p, i) => crumb(parts.slice(0, i + 1).join("/"), p)).slice(root ? 2 : 0)].join('<i class="chev"></i>'));
    $("#filesPath").lastElementChild.scrollIntoView({ block: "nearest", inline: "end" });
    const items = files.seen[path];
    const up = [...files.up.values()].filter((u) => u.folder === path && !items?.some((i) => i.name === u.name));
    const row = (f) => {
      const at = inFolder(path, f.name), s = server(at), gone = files.gone.has(at), u = files.up.get(at);
      return `<li data-item="${esc(at)}" data-row="${esc(at)}" ${gone ? 'class="deleting" inert' : ""}>${u ? `<u class="fill ${u.done ? "end" : ""}"><i data-up="${esc(at)}" style="transform:scaleX(${u.part})"></i></u>` : ""}
        ${f.dir ? `<button type="button" class="open" data-folder="${esc(at)}">${s ? srvIc(s, 20) : ic("folder", 20)}<span class="n">${esc(s?.name || f.name)}</span></button>`
          : `<span class="open">${ic("file", 20)}<span class="n" title="${esc(f.name)}">${esc(f.name)}</span></span><span class="dim small">${f.size == null ? "" : fmtSize(f.size)}</span>`}
        ${f.mtime ? `<span class="dim small when">${fmtTime(f.mtime)}</span>` : ""}
        ${f.dir || u ? "" : `<a class="btn sm sq" href="/api/files/download?path=${encodeURIComponent(at)}" download title="Download" aria-label="Download ${esc(f.name)}">${ic("save", 16)}</a>`}
        ${u || at === "servers" || s ? "" : `<button type="button" class="btn sm sq danger" data-file-del="${esc(at)}" title="Delete" aria-label="Delete ${esc(f.name)}">${ic("x", 16)}</button>`}${gone ? '<u class="sweep"></u>' : ""}</li>`;
    };
    const list = [...(items || []), ...up.map((u) => ({ name: u.name, size: u.size }))];
    const html = `<div data-key="${esc(path)}">${!items && !up.length ? '<div class="nil"><cube-load size="40"></cube-load></div>'
      : list.length ? `<ul class="list" data-list>${list.map(row).join("")}</ul>` : `<div class="nil">${ic("folder", 40)}<span>Empty</span></div>`}</div>`;
    files.shown = !items && !up.length ? null : { root, path };
    if (!slide) return void (old == null ? putFirst($("#filesList"), html) : put($("#filesList"), html));
    drawStill(() => put($("#filesList"), html));
    box.scrollTop = deeper > 0 ? 0 : files.at[path] || 0;
    $("#filesList").firstElementChild.animate([{ opacity: 0, transform: `translateX(${deeper * 40}px)` }, { opacity: 1, transform: "none" }], EASE);
    for (const c of [...$("#filesPath").children].slice(crumbs)) c.animate([{ opacity: 0, transform: "translateX(-10px)" }, { opacity: 1, transform: "none" }], EASE);
  }

  // A copy of something that goes away: it moves out while the new thing comes in.
  function ghostOut(el, home, x) {
    if (!el || !visible(el)) return;
    const a = el.getBoundingClientRect(), b = home.getBoundingClientRect();
    const g = el.cloneNode(true);
    for (const e of $$("[data-row], [data-item], [data-list], [data-up], [data-folder]", g).concat(g))
      for (const k of ["row", "item", "list", "up", "folder"]) e.removeAttribute(`data-${k}`);
    Object.assign(g.style, { position: "absolute", margin: 0, width: `${a.width}px`, left: `${a.left - b.left - home.clientLeft}px`, top: `${a.top - b.top - home.clientTop}px` });
    const holder = Object.assign(document.createElement("div"), { className: `${home.className} ghosts`, inert: true }); // looks like its old home
    holder.setAttribute("aria-hidden", "true");
    holder.append(g);
    home.parentNode.append(holder);
    Object.assign(holder.style, { left: `${home.offsetLeft + home.clientLeft}px`, top: `${home.offsetTop + home.clientTop}px`, width: `${home.clientWidth}px`, height: `${home.clientHeight}px` });
    g.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${x}px)` }], { duration: 140, easing: "ease-out", fill: "forwards" }).onfinish = () => holder.remove();
  }

  async function filesLoad(path = filesFromUrl()) {
    files.path = path;
    // Gives a known folder at once. A new one shows the cube only when it takes a moment.
    const known = !!files.seen[path];
    const slow = known ? null : setTimeout(() => files.path === path && filesRender(), 120);
    if (known) filesRender();
    try {
      const j = await api("GET", filesApi(path));
      clearTimeout(slow);
      files.seen[path] = j.items;
      if (files.path === path) filesRender();
    } catch (e) {
      clearTimeout(slow);
      if (files.path !== path) return;
      $("#filesList")._html = null; // the cube in the row goes away
      if (path === filesRoot()) { // a server that never started has no files yet
        files.seen[path] = [];
        return filesRender();
      }
      if (path && !known) return filesGo(filesRoot());
      say($("#filesPath"), e.message, true);
    }
  }

  function filesGo(path) {
    if (path === files.path) return;
    history.pushState(null, "", filesUrl(path));
    filesLoad(path);
  }

  const filesPut = (path, file, moved) => new Promise((done, fail) => {
    const x = new XMLHttpRequest(); // fetch can't tell how far an upload is
    x.open("PUT", filesApi(path));
    x.upload.onprogress = (e) => moved(e.loaded / (e.total || 1));
    x.onload = () => {
      let j = {};
      try { j = JSON.parse(x.responseText); } catch { /* not our answer */ }
      if (x.status === 200) done();
      else fail(new Error(j.error || `Error ${x.status}`));
    };
    x.onerror = () => fail(new Error("No connection"));
    x.send(file);
  });

  async function filesUpload(list) {
    const folder = files.path;
    const todo = [...list].filter((f) => !files.up.has(inFolder(folder, f.name)));
    for (const f of todo) files.up.set(inFolder(folder, f.name), { folder, name: f.name, size: f.size, part: 0 });
    filesRender();
    const send = async (f) => {
      const at = inFolder(folder, f.name), u = files.up.get(at);
      let bad = "";
      try {
        await Promise.all([pause(500), filesPut(at, f, (part) => {
          u.part = part * 0.95;
          const bar = $$("#filesList [data-up]").find((i) => i.dataset.up === at);
          if (bar) { bar.style.transition = "transform .3s"; bar.style.transform = `scaleX(${u.part})`; }
        })]);
        u.part = 1;
        u.done = true;
        filesRender();
        await pause(500);
      } catch (e) {
        bad = e.message;
      }
      files.up.delete(at);
      if (bad) {
        filesRender();
        return say($("#filesPath"), `${f.name}: ${bad}`, true);
      }
      const items = (files.seen[folder] || []).filter((i) => i.name !== f.name);
      files.seen[folder] = [...items, { name: f.name, dir: false, size: f.size, mtime: Date.now() / 1000 }]
        .sort((a, b) => b.dir - a.dir || a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
      filesRender();
    };
    // Three at a time.
    await Promise.all([0, 1, 2].map(async () => { while (todo.length) await send(todo.shift()); }));
  }

  async function filesDelete(at, btn) {
    const name = at.split("/").pop();
    const dir = files.seen[files.path]?.find((i) => i.name === name)?.dir;
    if (!await ask(btn, dir ? "Delete this folder?" : "Delete this file?", dir ? `${name} and everything in it is gone for good.` : name, "Delete")) return;
    const folder = files.path;
    files.gone.add(at);
    filesRender();
    let bad = "";
    try {
      await Promise.all([api("DELETE", filesApi(at)), pause(700)]);
      files.seen[folder] = files.seen[folder].filter((i) => i.name !== name);
    } catch (e) {
      bad = e.message;
    }
    files.gone.delete(at);
    filesRender();
    if (bad) say($$("#filesList [data-row]").find((r) => r.dataset.row === at), bad, true);
  }

  function initFiles() {
    const box = $("#filesBox");
    for (const el of [$("#viewFiles"), $("#mcFilesTab")]) el.addEventListener("click", (e) => {
      const t = e.target.closest("[data-folder], [data-file-del]");
      if (!t) return;
      if (t.dataset.fileDel) filesDelete(t.dataset.fileDel, t);
      else filesGo(t.dataset.folder);
    });
    $("#filesInput").addEventListener("change", (e) => {
      filesUpload(e.target.files);
      e.target.value = "";
    });
    let over = 0;
    const has = (e) => e.dataTransfer?.types.includes("Files");
    box.addEventListener("dragenter", (e) => { if (has(e)) { over += 1; box.classList.add("drop"); } });
    box.addEventListener("dragleave", (e) => { if (has(e) && --over <= 0) { over = 0; box.classList.remove("drop"); } });
    box.addEventListener("dragover", (e) => { if (has(e)) e.preventDefault(); });
    box.addEventListener("drop", (e) => {
      if (!has(e)) return;
      e.preventDefault();
      over = 0;
      box.classList.remove("drop");
      // A folder can't be sent as one file.
      const flat = [...e.dataTransfer.items].filter((i) => !i.webkitGetAsEntry?.()?.isDirectory).map((i) => i.getAsFile()).filter(Boolean);
      if (flat.length) filesUpload(flat);
      else say($("#filesPath"), "Pick files, not a folder. Or zip it first", true);
    });
    addEventListener("beforeunload", (e) => { if (files.up.size) e.preventDefault(); });
  }

  /* =================================================================== Home */
  let homePollT = null;

  // Home itself is in frontend/src/home. This gives it what it shows.
  let homeShown = false;
  const homeData = (problem) => ({
    loaded: mcLoaded,
    problem,
    servers: mcServers.map((s) => ({ ...s, deleting: mcDeleting.has(s.id), newPlayit: mcSwitch.has(s.id) })),
    latest: mcLatest,
    pricing: mcPricing,
    windows: win,
    windowsSize: winSize,
    windowsStopping: winIsStopping(),
  });
  function homeRender(problem = "") {
    if (view !== "home" || (!mcLoaded && !problem) || (window.cubby.isWizardOpen() && homeShown)) return;
    window.cubby.show(homeData(problem), { still: still || !homeShown });
    if (!homeShown && !document.documentElement.classList.contains("look")) enter($("#viewHome"));
    homeShown = true;
  }

  // Home: every server that runs tells at once who joins or leaves.
  const homeWatching = new Set();
  async function homeWatch(id) {
    if (homeWatching.has(id)) return;
    homeWatching.add(id);
    const on = () => mcServers.find((s) => s.id === id && s.state.status === "running");
    try {
      while (view === "home" && !document.hidden && on()) {
        const v = mcPl[id]?.v;
        const j = await api("GET", `/api/mc/servers/${id}/players${v ? `?since=${v}` : ""}`);
        mcPl[id] = j;
        if (!j.v) break;
        const s = on();
        if (s && String(s.state.players) !== String(j.online)) {
          s.state.players = j.online;
          homeRender();
        }
        await pause(100);
      }
    } catch { /* the next look at all servers tries again */ }
    homeWatching.delete(id);
  }

  function homeSchedule() {
    clearTimeout(homePollT);
    if (view !== "home" || document.hidden) return;
    for (const s of mcServers) if (s.state.status === "running") homeWatch(s.id);
    const busy = mcServers.some((s) => !["stopped", "running", "error"].includes(s.state.status)) || ["starting", "saving"].includes(win?.status);
    homePollT = setTimeout(homeLoad, busy ? 2000 : 4000);
  }

  async function homeLoad() {
    await Promise.all([mcLoad(), winLoad()]);
    homeSchedule();
  }

  /* ---- the window for a new server is in frontend/src/wizard. This is what it needs from here. */
  function openWizard(draft) {
    if (view !== "home") window.cubby.show(homeData(""), { still: true }); // it uses the prices and the names
    window.cubby.openWizard(draft && mcServers.find((s) => s.id === draft.id));
  }

  // Shows what is new in a server, without asking for all of them again.
  function mcChanged(server) {
    const i = mcServers.findIndex((s) => s.id === server.id);
    if (i >= 0) mcServers[i] = { ...mcServers[i], ...server };
  }

  const forWizard = {
    openWizard,
    goTo: go,
    refresh: mcLoad,
    wizardClosed() {
      mcRenderList();
      homeRender();
    },
    async openNewServer(id) {
      const j = await api("GET", "/api/mc/servers").catch(() => null);
      if (j) mcServers = j.servers;
      mcSetTab("console");
      mcSelect(id);
      location.hash = `#minecraft/${id}`;
      mcLoad();
    },
    deleteServer: mcDelete,
    saveSettings: mcFlushSave,
    addressChanged(server, { restart }) {
      mcChanged(server);
      if (server.address === "minekube") $('#mcForm [name="p.white-list"]').checked = !!server.props["white-list"];
      if (server.address === "playit") mcPlayitFollow(server.id);
      if (restart) mcRestart(mcServers.find((s) => s.id === server.id));
    },
    askRestart: (id, button) => mcRestartAsk(mcServers.find((s) => s.id === id), button),
  };

  function initHome() {
    document.addEventListener("click", (e) => {
      if (e.target.closest("[data-home=new]")) openWizard();
    });
    window.cubby.connect({
      ...forWizard,
      ask,
      serverAction: mcAct, // (action, id, row)
      windowsAction: (action, button) => (action === "start" ? winStart() : winStop(false, button)),
      copy: (text, button, what) => copy(text, what, button),
      openThemes: themePick,
    });
  }

  /* =================================================================== what you saw last
     A refresh shows it at once. You can look around, but start or change something only after the real state is in.
     It is kept in this browser tab only, for ten minutes, and the login page throws it away. */
  const SEEN_MS = 10 * 60 * 1000;
  const seenVersion = () => $(".brand small").textContent;
  addEventListener("pagehide", () => {
    if (!mcReal || !winReal || window.cubby.isWizardOpen()) return;
    try {
      const pre = $("#mcConsole");
      const log = mcLogFor && mcLogFor === mcSel ? { sid: mcSel, seq: mcLogSeq, boot: mcLogBoot, text: pre.textContent.slice(-30000) } : null;
      const pl = Object.fromEntries(Object.entries(mcPl).map(([id, p]) => [id, { ...p, v: "" }]));
      sessionStorage.cubbySeen = JSON.stringify({ t: Date.now(), version: seenVersion(), servers: mcServers.filter((s) => !mcDeleting.has(s.id)), pricing: mcPricing, latest: mcLatest, win, pl, files: mcFiles, log, top: $(".main").scrollTop, at: location.hash });
    } catch { /* no room: the next start loads as usual */ }
  });
  const SEEN_LOCK = "#homeList .act, #mcAct, #mcDetail [data-tab-body], #viewWindows";
  function seenReal() {
    if (!mcReal || (!winReal && view !== "minecraft")) return;
    $$("[data-old]").forEach((el) => { el.inert = false; delete el.dataset.old; });
  }
  function seenShow() {
    let s;
    try { s = JSON.parse(sessionStorage.cubbySeen); } catch { return false; }
    delete sessionStorage.cubbySeen;
    if (!s?.win || Date.now() - s.t > SEEN_MS || s.version !== seenVersion()) return false;
    mcServers = s.servers;
    mcPricing = s.pricing;
    mcLatest = s.latest || {};
    mcLoaded = true;
    win = s.win;
    Object.assign(mcPl, s.pl);
    mcFiles = s.files;
    drawStill(() => {
      view = document.body.dataset.view || "home";
      winRender();
      mcRenderList();
      if (view === "home") homeRender();
      if (view === "minecraft" && !mcOpenFromUrl()) return;
      if (s.log && s.log.sid === mcSel) {
        [mcLogFor, mcLogSeq, mcLogBoot] = [s.log.sid, s.log.seq, s.log.boot];
        $("#mcConsole").textContent = s.log.text;
        $("#mcConsole").scrollTop = 1e9;
      }
      if (mcFiles && mcFiles.sid === mcSel && ["plugins", "backups"].includes(mcTab)) {
        mcInstalled = new Set(mcFiles.plugins.map((p) => p.id).filter(Boolean));
        mcFilesRender();
        mcBackupRender();
      }
      if (s.at === location.hash) $(".main").scrollTop = s.top;
      $$(".enter").forEach((el) => el.classList.remove("enter", "one"));
    });
    for (const a of document.getAnimations()) if (a.effect.getComputedTiming().endTime !== Infinity) a.finish(); // nothing comes in
    $$(SEEN_LOCK).forEach((el) => { el.inert = true; el.dataset.old = ""; });
    return true;
  }

  /* =================================================================== view switching */
  // Gives a promise: all that the page shows is there.
  function onView(name, first = false) {
    view = name;
    mcRenderList();
    const el = $(`.view[data-view="${name}"]`);
    let all;
    slideBlocks(el);
    if (!first) enter(el);
    if (view === "home") {
      homeRender();
      all = homeLoad();
    } else clearTimeout(homePollT);
    if (view === "minecraft") {
      if (mcSel && !mcOpenFromUrl()) mcSyncUrl();
      mcTabBlock();
      all = mcLoad().then(() => {
        const log = mcPollLog();
        mcSchedule();
        mcLoadPlayers(true);
        return Promise.race([log, pause(1000)]); // an empty log has no answer yet
      });
    } else clearTimeout(mcPollT);
    if (view === "files") all = Promise.all([filesOpen(), mcReal || mcLoad().then(filesRender)]); // the names of the servers
    if (view === "windows") all = winLoad().then(winSchedule);
    else {
      clearTimeout(winPollT);
      if (winFrameOn) winRender(); // unloads the viewer (it keeps Windows awake while open)
    }
    return all;
  }
  document.addEventListener("mcg:view", (e) => {
    const sid = location.hash.split("/")[1];
    const other = e.detail === "minecraft" && view === "minecraft" && mcSel && sid !== mcSel && mcServers.some((s) => s.id === sid && !s.draft);
    if (other && wide.matches && !calm.matches && document.startViewTransition) mcSwap(() => onView(e.detail));
    else onView(e.detail);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    if (view === "home") homeLoad();
    if (view === "minecraft") {
      mcSchedule();
      mcPollLog();
      mcLoadPlayers();
    }
    if (view === "windows") winSchedule();
  });

  initHome();
  initMinecraft();
  initWindows();
  initFiles();
  document.fonts?.load('500 14px "JetBrains Mono"').catch(() => {}); // the address and the log do not change width later
  const shown = seenShow();
  const all = [onView(document.body.dataset.view || "home", true)]; // the page from the address
  if (view === "minecraft") all.push(winLoad());
  if (view === "windows") all.push(mcLoad());
  if (!shown) Promise.all([...all, Promise.race([document.fonts?.ready, pause(1500)])]).then(() => window.cubbyOpen?.(() => enter($(`.view[data-view="${view}"]`))));
})();
