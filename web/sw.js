/* Keeps the page of Cubby in the browser: it opens at once, also while Cubby on Modal still wakes up.
   Your servers and settings are never kept here, only the page itself. */
const PAGE = "cubby-page",
  FILES = "cubby-files";

addEventListener("install", () => skipWaiting());
addEventListener("activate", (e) => e.waitUntil(clients.claim()));

const forget = () => Promise.all([caches.delete(PAGE), caches.delete(FILES)]);

// The page of now. Gives "same", "new", or "out" when the login ended.
async function look() {
  const r = await fetch("/", { cache: "no-store" });
  if (r.redirected) {
    await forget();
    return "out";
  }
  if (!r.ok) return "same"; // Modal has a problem: what we have is better
  const kept = await caches.open(PAGE);
  const [old, html] = [await (await kept.match("/"))?.text(), await r.clone().text()];
  if (old === html) return "same";
  // First the files, so the new page is complete.
  const files = await caches.open(FILES);
  const names = [...html.matchAll(/"(\/static\/[\w.-]+\?v=\w+)"/g)].map((m) => m[1]);
  await Promise.all(names.map(async (n) => (await files.match(n)) || files.add(n)));
  await kept.put("/", r);
  for (const f of await files.keys())
    if (!names.includes(new URL(f.url).pathname + new URL(f.url).search)) await files.delete(f);
  return old === undefined ? "same" : "new";
}

async function page(e) {
  const kept = await (await caches.open(PAGE)).match("/");
  if (!kept) return fetch(e.request);
  e.waitUntil(
    look()
      .catch(() => "same")
      .then(async (now) => {
        if (now !== "same") (await clients.get(e.resultingClientId))?.postMessage(now);
      }),
  );
  return kept;
}

addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (e.request.mode === "navigate" && url.pathname === "/") e.respondWith(page(e));
  else if (url.pathname.startsWith("/static/") && url.searchParams.has("v"))
    e.respondWith(
      caches
        .open(FILES)
        .then((c) => c.match(e.request))
        .then((kept) => kept || fetch(e.request)),
    );
});

addEventListener("message", (e) => {
  if (e.data === "keep") e.waitUntil(look().catch(() => {}));
});
