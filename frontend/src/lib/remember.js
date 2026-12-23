/** After a refresh the page is there at once, as you left it. You can look around, but start or change something only
    after the real state is in (data.areServersReal). It is kept in this browser tab, for ten minutes. */
import { data } from "./data.svelte.js";

const MAX_AGE_MS = 10 * 60 * 1000;
const version = () => document.querySelector("#app").dataset.version;
const scroller = () => document.querySelector(".main");

const things = {};
/** Keeps `thing` too, an object of a part of the page. */
export const keep = (name, thing) => (things[name] = thing);

/** Gives a function that puts the page back at the place where you were, or null when there is nothing to show. */
export function recall() {
  let kept;
  try {
    kept = JSON.parse(sessionStorage.cubbySeen);
  } catch {
    return null;
  }
  delete sessionStorage.cubbySeen;
  if (!kept?.data?.desktops || kept.version !== version() || Date.now() - kept.time > MAX_AGE_MS) return null;
  Object.assign(data, kept.data);
  for (const name in kept.things) Object.assign(things[name] ?? {}, kept.things[name]);
  return () => {
    if (kept.address === location.hash) scroller().scrollTop = kept.scrollTop;
  };
}

const lastThings = new Set();
/** `action` runs just before the page is kept. Gives a function that stops that. */
export function beforeKept(action) {
  lastThings.add(action);
  return () => lastThings.delete(action);
}

/** `canKeep()` tells if this is a good moment. */
export function rememberWhenClosed(canKeep) {
  addEventListener("pagehide", () => {
    if (!data.areServersReal || !data.areDesktopsReal || !canKeep()) return;
    lastThings.forEach((action) => action());
    try {
      sessionStorage.cubbySeen = JSON.stringify({
        time: Date.now(),
        version: version(),
        address: location.hash,
        scrollTop: scroller().scrollTop,
        things,
        data: {
          loaded: true,
          servers: data.servers.filter((server) => !server.deleting),
          latest: data.latest,
          pricing: data.pricing,
          desktops: data.desktops,
          systems: data.systems,
          region: data.region,
          serverFiles: data.serverFiles,
          savedLogs: data.savedLogs,
          // Without `v`: the next question is answered at once.
          players: Object.fromEntries(
            Object.entries(data.players).map(([id, answer]) => [id, { ...answer, v: "" }]),
          ),
        },
      });
    } catch {
      // No room: the next start loads as usual.
    }
  });
}
