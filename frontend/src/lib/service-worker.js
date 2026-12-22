/** The browser keeps this page (web/sw.js), so it opens at once, also while Cubby still wakes up.
    After a deploy it opens the old one once, and then goes to the new one. */
const worker = navigator.serviceWorker;

export function startServiceWorker() {
  worker
    ?.register("/sw.js")
    .then(() => worker.ready)
    .then(({ active }) => active.postMessage("keep"))
    .catch(() => {});
  worker?.addEventListener("message", ({ data }) => {
    if (data === "out") location.href = "/login" + location.hash;
    const isTyping = document.activeElement?.matches("input, textarea");
    if (data === "new" && performance.now() < 30_000 && !isTyping) location.reload();
  });
}

/** The page is changed: keep the new one. */
export const keepPage = () => worker?.controller?.postMessage("keep");

export async function logOut() {
  await fetch("/api/logout", { method: "POST" }).catch(() => {});
  await Promise.all([caches.delete("cubby-page"), caches.delete("cubby-files")]).catch(() => {});
  location.href = "/login" + location.hash;
}
