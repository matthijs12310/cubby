/** Who plays, and the lists of players: whitelist, operators, banned. */
import { SvelteSet } from "svelte/reactivity";
import { api, wait } from "./api.js";
import { data, findServer } from "./data.svelte.js";
import { isRunning, loadServers } from "./servers.svelte.js";

/** Asks again and again. The server waits with its answer until someone joins or leaves, so you see it at once.
    `onerror` gets the text of an error, or "" when it works again. Gives a function that stops it. */
export function followPlayers(id, onerror = () => {}) {
  const stop = new AbortController();
  (async () => {
    let known = ""; // the first time: all there is now
    while (!stop.signal.aborted) {
      let pause = 3000;
      try {
        const question = known ? `?since=${known}` : "";
        const url = `/api/mc/servers/${id}/players${question}`;
        const answer = await api("GET", url, undefined, undefined, stop.signal);
        // The server is faster than the cube in a button: the lists wait until that button is done.
        if (isAtWork(id)) waiting[id] = answer;
        else show(id, answer);
        onerror("");
        known = answer.v;
        pause = answer.v ? 100 : answer.live ? 2500 : 6000;
      } catch (error) {
        if (stop.signal.aborted) return;
        known = "";
        onerror(error.message);
      }
      await wait(pause);
    }
  })();
  return () => stop.abort();
}

function show(id, answer) {
  delete waiting[id];
  data.players[id] = answer;
  const server = findServer(id);
  if (!server || !answer.live || !isRunning(server)) return;
  if (String(server.state.players) !== String(answer.online)) server.state.players = answer.online;
}

/** What is being changed now: "server button name". */
const busyPlayers = new SvelteSet();

/** Server id -> new lists that came while a button was at work. */
const waiting = {};

/** The star is one button: it makes someone operator, and takes it away again. The lock and the ban are the same. */
const OPPOSITES = { deop: "op", "whitelist-remove": "whitelist-add", unban: "ban" };
export const buttonOf = (action) => OPPOSITES[action] ?? action;

const keyOf = (id, action, name) => `${id} ${buttonOf(action)} ${name}`;
export const isPlayerBusy = (id, action, name) => busyPlayers.has(keyOf(id, action, name));
const isAtWork = (id) => [...busyPlayers].some((key) => key.startsWith(`${id} `));

/** `action` is like "ban". Gives the answer of Minecraft when it did nothing, like "already banned", or "". */
export async function changePlayer(id, action, name) {
  const key = keyOf(id, action, name);
  if (busyPlayers.has(key)) return "";
  busyPlayers.add(key);
  try {
    const [{ text = "" }] = await Promise.all([
      api("POST", `/api/mc/servers/${id}/players`, { action, name }),
      wait(450), // long enough to see that it works
    ]);
    show(id, await api("GET", `/api/mc/servers/${id}/players`));
    const didNothing = /already|nothing changed|not banned|not whitelisted|^Sent\./i.test(text);
    return didNothing ? text : "";
  } finally {
    busyPlayers.delete(key);
    if (waiting[id] && !isAtWork(id)) show(id, waiting[id]); // it went wrong, or they came just now
  }
}

/** Server id -> what the whitelist switch is set to, until Modal has it. */
const wanted = $state({});

export const isWhitelistOn = (id) => wanted[id] ?? data.players[id]?.whitelist_on ?? false;

/** You can press the switch fast: one request at a time, and the last press counts. */
export async function setWhitelist(id, isOn) {
  const isSending = id in wanted;
  wanted[id] = isOn;
  if (isSending) return;
  try {
    let sent;
    while (sent !== wanted[id]) {
      sent = wanted[id];
      await api("POST", `/api/mc/servers/${id}/players`, { action: sent ? "whitelist-on" : "whitelist-off" });
    }
    await loadServers(); // the same switch is in the settings
    show(id, await api("GET", `/api/mc/servers/${id}/players`));
  } finally {
    delete wanted[id];
  }
}
