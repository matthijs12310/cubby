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
    document.dispatchEvent(new CustomEvent("mcg:view", { detail: name }));
  }

  document.addEventListener("click", async (e) => {
    const el = e.target.closest("[data-act]");
    if (!el) return;
    if (el.dataset.act === "nav") showView(el.dataset.val);
    if (el.dataset.act === "logout") {
      await fetch("/api/logout", { method: "POST" }).catch(() => {});
      location.href = "/login" + location.hash;
    }
  });

  window.addEventListener("popstate", () => showView(viewFromUrl(), false));
  showView(viewFromUrl(), false);
})();
