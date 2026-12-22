/** The Minecraft versions of every kind of server. Each kind is asked once. */
import { api, wait } from "./api.js";

/** Kind -> {versions, latest, experimental} */
const known = $state({});
const asked = {};

/** What is known now. It is undefined until loadVersions() is done. */
export const versionsOf = (kind) => known[kind];

export function loadVersions(kind) {
  asked[kind] ||= ask(kind).catch((error) => {
    delete asked[kind]; // the next time it asks again
    throw error;
  });
  return asked[kind].then(() => known[kind]);
}

async function ask(kind) {
  const load = async () => (known[kind] = await api("GET", `/api/mc/versions?kind=${kind}`));
  await load();
  if (!known[kind].experimental) askForExperimental(load, kind);
}

/** The first time, Cubby still looks up which ones are experimental. */
async function askForExperimental(load, kind) {
  for (let i = 0; i < 5 && !known[kind].experimental; i++) {
    await wait(2500);
    await load().catch(() => {});
  }
}

export function isExperimental(kind, version) {
  const { experimental, latest } = known[kind] ?? {};
  return !!experimental?.includes(version === "latest" ? latest : version);
}

/** The version that a server runs. `latest`: kind -> the newest version. */
export function versionOf(server, latest) {
  const known = [server.state?.version, server.version, latest[server.kind || "paper"]];
  return known.find((version) => version && version !== "latest") || "Latest";
}
