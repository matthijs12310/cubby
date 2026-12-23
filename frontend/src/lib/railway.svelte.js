/** The addresses on Railway: joining one starts its server. The steps are in dashboard/railway.py. */
import { api, wait } from "./api.js";
import { loadServers } from "./servers.svelte.js";

export const railway = $state({
  loaded: false,
  /** Why it could not be loaded. */
  problem: "",
  connected: false,
  /** [{server, address, status}]. The status is "awake", "asleep", "starting", "stopped", or "" when nobody knows. */
  addresses: [],
  /** Of your plan on Railway. */
  used: 0,
  places: 3,
  isFull: false,
  /** Railway did not answer Cubby. The addresses still work. */
  warning: "",
  /** The ids of the servers that get an address now. */
  making: [],
});

/** Goes up with every change here, so an older answer is not shown. */
let changes = 0;

export async function loadRailway() {
  const changesBefore = changes;
  try {
    const answer = await api("GET", "/api/railway/addresses");
    if (changesBefore !== changes) return;
    const { connected, addresses, used, places, is_full: isFull, problem: warning } = answer;
    Object.assign(railway, {
      connected,
      addresses,
      used,
      places,
      isFull,
      warning,
      problem: "",
      loaded: true,
    });
  } catch (error) {
    if (!railway.loaded) railway.problem = error.message;
  }
}

/** Does something, and shows how it is after that. */
async function change(work) {
  changes += 1;
  try {
    return await work();
  } finally {
    changes += 1;
    await Promise.all([loadRailway(), loadServers()]);
  }
}

/** From now on this address starts another server. Does that one have an address too? Then they swap. */
export function switchTo(address, server) {
  const from = address.server;
  const other = railway.addresses.find((one) => one.server === server);
  if (other) other.server = from;
  address.server = server; // at once. When it goes wrong, the next list puts it back
  return change(() => api("PATCH", `/api/railway/addresses/${from}`, { server }));
}

export const deleteAddress = ({ server }) =>
  change(() => api("POST", `/api/mc/servers/${server}/gate`, { action: "off" }));

/** Makes the address of this server on Railway, or repairs it. Gives the changed server. */
export async function putOnRailway(id) {
  for (let tries = 1; ; tries += 1) {
    try {
      return (await api("POST", `/api/mc/servers/${id}/railway`)).server;
    } catch (error) {
      // A phone that sleeps loses the answer, but the work goes on. Asking again gives the same address.
      if (!(error instanceof TypeError) || tries === 4) throw error;
      await wait(1500);
    }
  }
}

export const repairAddress = ({ server }) => change(() => putOnRailway(server));

export async function addAddress(id) {
  railway.making.push(id);
  try {
    await putOnRailway(id);
    changes += 1;
    await Promise.all([loadRailway(), loadServers()]);
  } finally {
    railway.making = railway.making.filter((other) => other !== id);
  }
}
