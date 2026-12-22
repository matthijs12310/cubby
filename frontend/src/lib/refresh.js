/** Asks Modal for news again and again, while you look at the page. */
import { data } from "./data.svelte.js";
import { page } from "./page.svelte.js";
import { loadServers } from "./servers.svelte.js";
import { loadWindows } from "./windows.svelte.js";

const NORMAL_MS = 4000;
/** While something starts or stops. */
const BUSY_MS = 2000;

const isBusy = () =>
  data.servers.some(
    (server) => !server.draft && !["stopped", "running", "error"].includes(server.state.status),
  ) ||
  ["starting", "saving"].includes(data.windows?.status) ||
  data.windowsStopping;

/** The Files page shows no states, so it does not keep Modal awake. */
const isNeeded = () => !document.hidden && page.name !== "files";

let timer;
let round = 0;

/** Loads everything now, and from here on every few seconds. */
export async function refresh() {
  const thisRound = ++round;
  clearTimeout(timer);
  await Promise.all([loadServers(), loadWindows()]);
  if (thisRound === round && isNeeded()) timer = setTimeout(refresh, isBusy() ? BUSY_MS : NORMAL_MS);
}

document.addEventListener("visibilitychange", () => (document.hidden ? clearTimeout(timer) : refresh()));
