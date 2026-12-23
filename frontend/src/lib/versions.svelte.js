/** The Minecraft versions of every kind of server. Each kind is asked once. */
import { api, wait } from "./api.js";

/** Kind -> {versions, latest, experimental, isComplete} */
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
  const load = async () => {
    const answer = await api("GET", `/api/mc/versions?kind=${kind}`);
    known[kind] = { ...answer, isComplete: !!(answer.latest && answer.experimental) };
  };
  await load();
  if (!known[kind].isComplete) askForTheRest(load, kind);
}

/** The first time, Cubby still looks up which one is the latest, and which ones are experimental. */
async function askForTheRest(load, kind) {
  for (let i = 0; i < 10 && !known[kind].isComplete; i++) {
    await wait(1200);
    await load().catch(() => {});
  }
  known[kind].isComplete = true; // show what there is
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
