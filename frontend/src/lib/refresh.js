/** Asks Modal for news again and again, while you look at the page. */
import { data } from "./data.svelte.js";
import { isMakingAddress, loadPlayit } from "./playit.svelte.js";
import { page } from "./page.svelte.js";
import { loadRailway } from "./railway.svelte.js";
import { loadServers } from "./servers.svelte.js";
import { isStopping, loadDesktops } from "./desktops.svelte.js";

const NORMAL_MS = 4000;
/** While something starts or stops. */
const BUSY_MS = 2000;

const isBusy = () =>
  data.servers.some(
    (server) => !server.draft && !["stopped", "running", "error"].includes(server.state.status),
  ) ||
  (page.name === "playit" && isMakingAddress()) ||
  data.desktops.some(({ id, state }) => ["starting", "saving"].includes(state.status) || isStopping(id));

/** The Files page shows no states, so it does not keep Modal awake. */
const isNeeded = () => !document.hidden && page.name !== "files";

let timer;
let round = 0;

/** Loads everything now, and from here on every few seconds. */
export async function refresh() {
  const thisRound = ++round;
  clearTimeout(timer);
  await Promise.all([
    loadServers(),
    loadDesktops(),
    page.name === "playit" && loadPlayit(),
    page.name === "railway" && loadRailway(),
  ]);
  if (thisRound === round && isNeeded()) timer = setTimeout(refresh, isBusy() ? BUSY_MS : NORMAL_MS);
}

document.addEventListener("visibilitychange", () => (document.hidden ? clearTimeout(timer) : refresh()));
