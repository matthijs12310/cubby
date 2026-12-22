/* Page shell: menu, switching pages, log out. The pages themselves are in servers.js. */
(() => {
  "use strict";
  const views = Object.fromEntries(Array.from(document.querySelectorAll("[data-view].view"), (el) => [el.dataset.view, el]));
  let current = "";

  // The page is kept in the address (#minecraft), so refresh, the back button and bookmarks work.
  const viewFromUrl = () => decodeURIComponent(location.hash.slice(1)).split("/")[0];

  function showView(name, addToHistory = true) {
    if (!views[name]) name = "home";
    if (addToHistory && name !== current) history.pushState(null, "", name === "home" ? location.pathname : `#${name}`);
    current = name;
    document.body.dataset.view = name;
    for (const [k, el] of Object.entries(views)) el.hidden = k !== name;
    document.querySelectorAll('[data-act="nav"]').forEach((b) => {
      if (b.dataset.val === name) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
    phoneMenu();
    document.dispatchEvent(new CustomEvent("mcg:view", { detail: name }));
  }

  // Phone: with a server open, the menu holds the tabs of that server.
  function phoneMenu() {
    const [home, server] = document.querySelectorAll(".bn > div");
    const to = current === "minecraft" ? server : home;
    if (to.hidden) {
      home.hidden = to !== home;
      server.hidden = to !== server;
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
        [...to.children].forEach((b, i) => b.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { duration: 260, delay: i * 30, easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" }));
      }
    }
    slideMenu();
  }

  // Phone: the block behind the open page slides along.
  function slideMenu() {
    const to = document.querySelector(".bn > div:not([hidden]) [aria-current]");
    const u = document.querySelector(".bn u");
    if (!to?.offsetWidth) return;
    const first = !u.style.width;
    if (first) u.style.transition = "none";
    u.style.width = `${to.offsetWidth}px`;
    u.style.transform = `translateX(${to.offsetLeft}px)`;
    if (first) { void u.offsetWidth; u.style.transition = ""; }
  }
  addEventListener("resize", slideMenu);
  document.addEventListener("mcg:tab", slideMenu);

  document.addEventListener("click", async (e) => {
    // A link to where you already are: nothing to open again.
    if (e.target.closest("a[aria-current]")?.getAttribute("href") === location.hash) e.preventDefault();
    const el = e.target.closest("[data-act]");
    if (!el) return;
    if (el.dataset.act === "nav" && el.dataset.val !== document.body.dataset.view) showView(el.dataset.val);
    if (el.dataset.act === "logout") {
      await fetch("/api/logout", { method: "POST" }).catch(() => {});
      await Promise.all([caches.delete("cubby-page"), caches.delete("cubby-files")]).catch(() => {});
      location.href = "/login" + location.hash;
    }
  });

  // The browser keeps this page (sw.js), so it opens at once. After a deploy it opens the old one once, and then goes to the new one.
  const sw = navigator.serviceWorker;
  sw?.register("/sw.js").then(() => sw.ready).then((r) => r.active.postMessage("keep")).catch(() => {});
  sw?.addEventListener("message", (e) => {
    if (e.data === "out") location.href = "/login" + location.hash;
    if (e.data === "new" && performance.now() < 30000 && !document.activeElement?.matches("input, textarea")) location.reload();
  });
  document.addEventListener("mcg:theme", () => sw?.controller?.postMessage("keep")); // the colors are in the page

  document.addEventListener("mcg:go", (e) => showView(e.detail));
  window.addEventListener("popstate", () => showView(viewFromUrl(), false));
  showView(viewFromUrl(), false);

  // The first time (after the login, or without anything to show): the cube turns until all is there. Then it
  // becomes the logo and the page comes in. servers.js calls cubbyOpen. A refresh shows the page as you left it.
  const root = document.documentElement;
  const big = document.querySelector("#cubeIn");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const EASE = "cubic-bezier(.2,.8,.2,1)";
  const over = (el, to) => { // from the place of the big cube to the place of another box
    const b = el.getBoundingClientRect();
    return `translate(${to.left + to.width / 2 - b.left - b.width / 2}px,${to.top + to.height / 2 - b.top - b.height / 2}px) scale(${to.height / b.height})`;
  };
  const start = big.style.transform || "none"; // the place on the login page, or the middle
  if (start === "none" && !calm) big.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 250, easing: EASE });
  if (!root.classList.contains("look")) big.remove();
  window.cubbyOpen = (enter = () => {}) => {
    if (!root.classList.contains("look")) return;
    clearTimeout(late);
    root.classList.remove("look");
    if (!big.isConnected) return;
    if (calm) return big.remove();
    enter();
    slideMenu();
    big.setAttribute("still", "");
    big.style.display = "block";
    const logo = [".brand svg", ".hb svg"].map((s) => document.querySelector(s)).find((el) => el.getBoundingClientRect().width);
    const side = [...document.querySelectorAll(".side > *:not(.brand), .brand > :not(svg), .hb strong")].filter((el) => el.offsetWidth);
    side.forEach((el, i) => el.animate([{ opacity: 0, transform: "translateX(-16px)" }, { opacity: 1, transform: "none" }], { duration: 360, delay: 90 + i * 25, easing: EASE, fill: "backwards" }));
    if (logo) logo.style.visibility = "hidden";
    big.style.transform = "";
    big.animate(logo ? [{ transform: start }, { transform: over(big, logo.getBoundingClientRect()) }] : [{ opacity: 1, transform: start }, { opacity: 0, transform: "scale(1.5)" }], { duration: logo ? 560 : 300, easing: EASE, fill: "forwards" })
      .finished.finally(() => { if (logo) logo.style.visibility = ""; big.remove(); });
  };
  const late = setTimeout(() => window.cubbyOpen(), 9000); // something does not answer: show what there is
})();
