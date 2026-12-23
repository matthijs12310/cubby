/** Players with a newer or older Minecraft than the server. `joins` of a server is {newer, older, risky}: `older` is the
    oldest version that can join, or "". See servers/via.py. */
import { data } from "./data.svelte.js";
import { isOlder } from "./minecraft.js";
import { versionsOf } from "./versions.svelte.js";

/** The same as in servers/software.py. */
const FROM = { paper: [1, 17], purpur: [1, 17], folia: [1, 19, 4], fabric: [26] };
const FABRIC_TOO = ["1.17.1", "1.18.2", "1.19.4", "1.20.6", "1.21.11"];

export const OLDEST = "1.8";
/** Versions where the game talks in another way than the one before. From 26 on they come from the list of the server. */
const BEFORE_26 =
  "1.21.11 1.21.9 1.21.7 1.21.6 1.21.5 1.21.4 1.21.2 1.21 1.20.5 1.20.3 1.20.2 1.20 1.19.4 1.19.3 1.19.1 1.19 1.18.2 1.18 1.17.1 1.17 1.16.4 1.16.2 1.16 1.15 1.14 1.13 1.12 1.11 1.10 1.9 1.8".split(
    " ",
  );

export function canLetOthersIn({ kind = "paper", version = "latest" }) {
  if (kind === "fabric" && FABRIC_TOO.includes(version)) return true;
  return !!FROM[kind] && (version === "latest" || !isOlder(version, FROM[kind]));
}

/** The version of the server as a number. "" when we don't know yet what "latest" is. */
const ownVersion = ({ kind = "paper", version = "latest" }) =>
  version === "latest" ? versionsOf(kind)?.latest || data.latest[kind] || "" : version;

/** What you can pick for `older`, the newest first. */
export function olderVersions(server) {
  const known = versionsOf(server.kind || "paper");
  const own = ownVersion(server);
  const all = [...(known?.versions ?? []).filter((one) => !isOlder(one, [26])), ...BEFORE_26];
  return own ? all.filter((one) => isOlder(one, numbers(own))) : BEFORE_26;
}

/** The same as in servers/via.py: the makers of ViaVersion warn that these are easy to abuse. One line for each protocol. */
const RISKY = [["1.20.5", "1.20.6"], ["1.21", "1.21.1"], ["1.21.2", "1.21.3"], ["1.21.4"]];
const numbers = (version) => version.split(".").map(Number);

/** The risky versions that `joins` would let in, like "1.20.5 to 1.21.4". "" when there are none, and also when the
    server itself is one of them: then blocking the others does not help. */
export function riskyVersions(server, joins) {
  const own = ownVersion(server) || "26";
  if (!canLetOthersIn(server) || RISKY.flat().includes(own)) return "";
  const found = RISKY.flat().filter((version) =>
    isOlder(version, numbers(own)) ? joins.older && !isOlder(version, numbers(joins.older)) : joins.newer,
  );
  if (!found.length) return "";
  return found.length === 1 ? found[0] : `${found[0]} to ${found.at(-1)}`;
}
