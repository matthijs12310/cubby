/** Tells if there is a newer Cubby. You install it with the setup page: that also updates a Cubby that is there. */
import { api } from "./api.js";

export const UPDATE_PAGE = "https://getcubby.vercel.app";
const EVERY_MS = 3600 * 1000;

/** `newest` is "" when this one is the newest. */
export const update = $state({ newest: "" });

const numbers = (version) => version.split(".").map(Number);

export function isNewer(version, own) {
  const [a, b] = [numbers(version), numbers(own)];
  const place = a.findIndex((number, i) => number !== b[i]);
  return place >= 0 && a[place] > b[place];
}

export async function lookForUpdate(own) {
  const { newest } = await api("GET", "/api/update").catch(() => ({}));
  update.newest = newest && isNewer(newest, own) ? newest : "";
  setTimeout(() => lookForUpdate(own), EVERY_MS);
}
