/** Tells if there is a newer Cubby. You install it with the setup page: that also updates a Cubby that is there.
    That page talks to this one (see "the Cubby that opened this page" in web/setup.html): it asks "is this you?", and
    tells when the new one runs. Then it closes itself, and this page opens again as the new version. */
import { api } from "./api.js";

const UPDATE_PAGE = "https://getcubby.vercel.app";
const EVERY_MS = 3600 * 1000;
const RELOADED = "cubbyReloaded";
/** The version you had when you pressed Update. */
const UPDATING = "cubbyUpdatingFrom";

/** `newest` is "" when this one is the newest. */
export const update = $state({ newest: "", /** Shows the message that it worked. */ justInstalled: "" });

const numbers = (version) => version.split(".").map(Number);

export function isNewer(version, own) {
  const [a, b] = [numbers(version), numbers(own)];
  const place = a.findIndex((number, i) => number !== b[i]);
  return place >= 0 && a[place] > b[place];
}

/** Opens the setup page in a new tab. It must be able to talk to us, so no "noopener". */
export function openUpdate() {
  localStorage.setItem(UPDATING, ownVersion);
  window.open(`${UPDATE_PAGE}/#update`, "cubby-update");
}

window.addEventListener("message", ({ origin, source, data }) => {
  if (origin !== UPDATE_PAGE || !["is-this-you", "updated"].includes(data?.cubby)) return;
  source.postMessage({ cubby: "yes" }, origin);
  if (data.cubby === "updated") location.reload();
});

let ownVersion = "";

/** Is this the new version, after you pressed Update? Then the page tells it. Call it when the page is there. */
export function tellIfUpdated(own) {
  ownVersion = own;
  const before = localStorage.getItem(UPDATING);
  if (!before || !isNewer(own, before)) return;
  localStorage.removeItem(UPDATING);
  update.justInstalled = own;
}

let timer;
export async function lookForUpdate(own) {
  clearTimeout(timer);
  const { newest } = await api("GET", "/api/update").catch(() => ({}));
  update.newest = newest && isNewer(newest, own) ? newest : "";
  timer = setTimeout(() => lookForUpdate(own), EVERY_MS);
}

/** You come back to this page after an update that could not talk to it, like on an iPhone. One time for each version,
    because an old Cubby can still answer for a moment. */
export function lookWhenYouComeBack(own) {
  document.addEventListener("visibilitychange", async () => {
    if (document.hidden || !update.newest) return;
    const { version } = await api("GET", "/api/update").catch(() => ({}));
    const isBusy = document.querySelector("#wizard");
    if (!version || !isNewer(version, own) || isBusy || sessionStorage.getItem(RELOADED) === version) return;
    sessionStorage.setItem(RELOADED, version);
    location.reload();
  });
}
