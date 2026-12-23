/** The connections with playit.gg and their addresses. The steps are in dashboard/playit_setup.py. */
import { api, wait } from "./api.js";
import { loadServers } from "./servers.svelte.js";

/** The kinds of addresses. The ids are those of playit.gg. */
export const ADDRESS_KINDS = [
  { id: "minecraft-java", name: "Java", icon: "cube" },
  { id: "nethernet-with-signaling", name: "Bedrock", icon: "phone" },
  { id: "terraria", name: "Terraria", icon: "tree" },
];

export const playit = $state({
  loaded: false,
  /** Why it could not be loaded. */
  problem: "",
  /** [{id, problem, bad_key, used_by, addresses: [{id, type, address, problem, server, fits}]}] `used_by` is the server that
      is on, `fits` are the servers that can use the address. "" is nobody. */
  connections: [],
  premium: false,
  places: 4,
  /** Connecting: {step: "off", "waiting" or "connected", url, problem} */
  claim: { step: "off" },
  /** `others`: [{id, name, online}], the agents that Cubby does not use. They are only known with an API key. */
  agents: { has_key: false, problem: "", others: [] },
  /** You just connected the first time: the setup goes on with the API key. */
  needsKey: false,
  /** You removed a connection, but its agent is still on playit.gg. */
  agentLeft: false,
  /** Connection id -> the kinds of addresses that are being made. */
  making: {},
});

/** Goes up with every change here, so an older answer is not shown. */
let changes = 0;

export async function loadPlayit() {
  const changesBefore = changes;
  try {
    const { connections, premium, places, agents } = await api("GET", "/api/playit");
    if (changesBefore !== changes) return;
    Object.assign(playit, { connections, premium, places, agents, problem: "", loaded: true });
  } catch (error) {
    if (!playit.loaded) playit.problem = error.message;
  }
}

/** Does something, and shows how it is after that. */
async function change(work) {
  changes += 1;
  try {
    return await work();
  } finally {
    changes += 1;
    await Promise.all([loadPlayit(), loadServers()]);
  }
}

const pathOf = (connection, address) => `/api/playit/${connection.id}/addresses/${address.id}`;

export function assign(connection, address, server) {
  for (const { addresses } of playit.connections)
    for (const other of addresses)
      if (server && other.server === server && other.type === address.type) other.server = "";
  address.server = server; // at once. When it goes wrong, the next list puts it back
  return change(() => api("PATCH", pathOf(connection, address), { server }));
}

export const deleteAddress = (connection, address) =>
  change(() => api("DELETE", pathOf(connection, address)));

export async function removeConnection(connection) {
  const answer = await change(() => api("DELETE", `/api/playit/${connection.id}`));
  playit.agentLeft = !!answer?.agent_left;
}

export async function saveApiKey(key) {
  await change(() => api("PUT", "/api/playit/api-key", { key }));
  playit.agentLeft = playit.needsKey = false;
}
export const forgetApiKey = () => change(() => api("DELETE", "/api/playit/api-key"));
export const deleteAgent = ({ id }) => change(() => api("DELETE", `/api/playit/agents/${id}`));

export async function addAddress(connection, type) {
  const { id } = connection;
  playit.making[id] = [...(playit.making[id] ?? []), type];
  try {
    for (;;) {
      const answer = await api("POST", `/api/playit/${id}/addresses`, { type });
      if (answer.step === "problem") throw new Error(answer.problem);
      if (answer.step === "made") break;
      await wait(2500);
    }
    await change(async () => {});
  } finally {
    const left = [...playit.making[id]];
    left.splice(left.indexOf(type), 1);
    playit.making[id] = left;
  }
}

/** Playit.gg makes the name of a new address in some seconds. */
export const isMakingAddress = () =>
  playit.connections.some(({ addresses }) => addresses.some(({ address, problem }) => !address && !problem));

// ---- connecting

export const API_KEYS_PAGE = "https://playit.gg/account/details/api-keys";
/** The tab with playit.gg that we opened. */
let playitTab = null;

/** Call it in a click: it opens playit.gg in a new tab. `old` is a connection that does not work any more: it goes away
    first. */
export async function connect({ old } = {}) {
  // Open the tab during the click, or the browser blocks it as a popup.
  const tab = window.open("", "_blank");
  try {
    if (old) await removeConnection(old);
    playit.claim = await api("POST", "/api/playit/connect");
  } catch (error) {
    if (old && playit.connections.some(({ id }) => id === old.id)) {
      tab?.close();
      throw error; // it shows at the old one
    }
    playit.claim = { step: "off", problem: error.message };
  }
  if (tab && playit.claim.step === "waiting") {
    // The first time we move this tab on later. A browser only allows that while the tab knows who opened it.
    if (playit.connections.length || playit.agents.has_key) tab.opener = null;
    else playitTab = tab;
    tab.location = playit.claim.url;
  } else tab?.close();
}

export const stopConnecting = async () => (playit.claim = await api("POST", "/api/playit/cancel"));

/** Asks again and again until you approved it. Gives a function that stops it. */
export function followClaim() {
  let isStopped = false;
  (async () => {
    while (!isStopped) {
      const answer = await api("POST", "/api/playit/check").catch(() => null);
      if (isStopped) return;
      if (answer?.step === "connected") {
        await loadPlayit();
        playit.needsKey = playit.connections.length === 1 && !playit.agents.has_key;
        // You are still on playit.gg: its tab goes on to the page for the key, so you go there only once.
        if (playit.needsKey && playitTab && !playitTab.closed) playitTab.location = API_KEYS_PAGE;
        playitTab = null;
      }
      if (answer) playit.claim = answer;
      if (answer && answer.step !== "waiting") return;
      await wait(2500);
    }
  })();
  return () => (isStopped = true);
}
