/** Tells if there is a newer Cubby, and installs it. Cubby does that itself (servers/self_update.py): this page only
    asks for it, shows how far it is, and opens again when the new one runs.
    When that does not work, the setup page can also update a Cubby. That page talks to this one (see "the Cubby that
    opened this page" in web/setup.html): it asks "is this you?", and tells when the new one runs. */
import { api, wait } from "./api.js";

const UPDATE_PAGE = "https://getcubby.vercel.app";
const EVERY_MS = 3600 * 1000;
/** When you come back to this page. Cubby itself does not ask GitHub more often than this. */
const AGAIN_MS = 300 * 1000;
/** So long without any answer, and something is wrong. The new one needs some seconds to start. */
const LONGEST_SILENCE_MS = 120_000;
/** So long it says that the update worked. */
const DONE_MS = 8000;
const RELOADED = "cubbyReloaded";
/** The version you had when you pressed Update. */
const UPDATING = "cubbyUpdatingFrom";

export const update = $state({
  /** "" when this one is the newest. */
  newest: "",
  /** What it is doing now: { text, part }, part is 0 to 1. Null when there is no update going on. */
  work: null,
  /** Why the last update did not work. */
  problem: "",
  /** Shows the message that it worked. */
  justInstalled: "",
});

const numbers = (version) => version.split(".").map(Number);

/** Is this page the newest one? False when GitHub did not answer: then we don't know. */
const isNewest = (newest) => !!newest && !isNewer(newest, ownVersion);

export function isNewer(version, own) {
  const [a, b] = [numbers(version), numbers(own)];
  const place = a.findIndex((number, i) => number !== b[i]);
  return place >= 0 && a[place] > b[place];
}

let ownVersion = "";

export async function startUpdate() {
  if (update.work) return;
  update.problem = "";
  update.work = { text: "Starting", part: 0 };
  localStorage.setItem(UPDATING, ownVersion);
  try {
    const { work } = await api("POST", "/api/update");
    follow(work);
  } catch (error) {
    stopWith(error.message);
  }
}

function stopWith(problem) {
  update.work = null;
  update.problem = problem;
}

export function closeProblem() {
  update.problem = "";
  api("DELETE", "/api/update").catch(() => {});
}

/** Until the new one answers. While it takes the place of the old one there can be no answer for a moment. */
async function follow(work) {
  let heardAt = Date.now();
  update.work = work;
  while (true) {
    await wait(1000);
    const now = await api("GET", "/api/update", undefined, undefined, AbortSignal.timeout(10_000)).catch(
      () => null,
    );
    if (!now) {
      if (Date.now() - heardAt > LONGEST_SILENCE_MS)
        return stopWith("Cubby does not answer. Refresh this page.");
      continue;
    }
    heardAt = Date.now();
    if (now.work?.step === "error") return stopWith(now.work.problem);
    if (now.work) update.work = now.work;
    else if (isNewer(now.version, ownVersion)) return openNew();
    else if (isNewest(now.newest)) return stopWith("There was nothing new to install.");
  }
}

async function openNew() {
  update.work = { text: "Opening", part: 1 };
  await window.caches?.delete("cubby-page").catch(() => {}); // else the browser shows the old page first
  location.reload();
}

/** Opens the setup page in a new tab. It must be able to talk to us, so no "noopener". */
export function openSetupPage() {
  localStorage.setItem(UPDATING, ownVersion);
  window.open(`${UPDATE_PAGE}/#update`, "cubby-update");
}

window.addEventListener("message", ({ origin, source, data }) => {
  if (origin !== UPDATE_PAGE || !["is-this-you", "updated"].includes(data?.cubby)) return;
  source.postMessage({ cubby: "yes" }, origin);
  if (data.cubby === "updated") location.reload();
});

/** Is this the new version, after you pressed Update? Then the page tells it. Call it when the page is there. */
export function tellIfUpdated() {
  const before = localStorage.getItem(UPDATING);
  if (!before || !isNewer(ownVersion, before)) return;
  localStorage.removeItem(UPDATING);
  update.justInstalled = ownVersion;
  setTimeout(() => (update.justInstalled = ""), DONE_MS);
}

let timer;
let lookedAt = 0;
/** Now, and then every hour. `own` is the version of this page. */
export async function lookForUpdate(own) {
  ownVersion = own;
  clearTimeout(timer);
  timer = setTimeout(() => lookForUpdate(own), EVERY_MS);
  use(await api("GET", "/api/update").catch(() => ({})));
}

/** You pressed the version number. Gives true when there is a newer one. */
export async function lookNow() {
  use(await api("GET", "/api/update?now=true"));
  return !!update.newest;
}

function use({ newest, work }) {
  if (newest) lookedAt = Date.now();
  if (update.work) return;
  if (newest !== undefined) update.newest = newest && isNewer(newest, ownVersion) ? newest : "";
  // Started before a refresh, or on another device. The new page can already be there during the last step: then this one
  // has nothing to wait for.
  if (work?.step === "busy" && !isNewest(newest)) follow(work);
  if (work?.step === "error") update.problem = work.problem;
}

/** You come back to this page: is there something new since then? And maybe Cubby was updated somewhere else, then the
    page opens again. One time for each version, because an old Cubby can still answer for a moment. */
export function lookWhenYouComeBack(own) {
  document.addEventListener("visibilitychange", async () => {
    if (document.hidden || update.work) return;
    if (!update.newest && Date.now() - lookedAt < AGAIN_MS) return;
    const answer = await api("GET", "/api/update").catch(() => ({}));
    use(answer);
    const { version } = answer;
    const isBusy = document.querySelector("#wizard");
    if (!version || !isNewer(version, own) || isBusy || sessionStorage.getItem(RELOADED) === version) return;
    sessionStorage.setItem(RELOADED, version);
    location.reload();
  });
}
