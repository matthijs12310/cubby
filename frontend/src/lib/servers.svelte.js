/** The Minecraft servers: load them, and everything you can do with a whole server. */
import { api, wait } from "./api.js";
import { Asked } from "./asked.js";
import { data, findServer } from "./data.svelte.js";
import { isOff } from "./power.js";
import { refresh } from "./refresh.js";
import { keep } from "./remember.js";
import { addUnsaved, saveSettings } from "./settings.svelte.js";

/** Servers that are being deleted stay in sight until they are really gone: id -> {server, index, isHidden} */
const deleting = new Map();
/** Servers where playit.gg is just picked. */
const newPlayit = new Set();
/** Servers where Start, Stop or Restart is just pressed. */
const asked = new Asked();
/** Goes up when something is changed here. A list that was asked before that is old. */
let changes = 0;

export async function loadServers() {
  const changesBefore = changes;
  try {
    const answer = await api("GET", "/api/mc/servers");
    if (changesBefore !== changes) return loadServers();
    data.pricing = answer.pricing ?? null;
    data.latest = answer.latest ?? data.latest;
    data.movedTo = answer.moved_to ?? "";
    data.needsNewIcon = !!answer.new_icon;
    data.hasPlayit = !!answer.playit;
    show(answer.servers ?? []);
    data.problem = "";
    data.loaded = data.areServersReal = true;
  } catch (error) {
    if (!data.areServersReal) data.problem = error.message;
  }
}

function show(servers) {
  const list = servers
    .filter((server) => !deleting.has(server.id))
    .map(addUnsaved)
    .map(withAsked);
  for (const { server, index, isHidden } of deleting.values())
    if (!isHidden) list.splice(index, 0, { ...server, deleting: true });
  for (const server of list) server.newPlayit = newPlayit.has(server.id);
  data.servers = list;
}

/** What you just pressed wins from an answer that does not know it yet. */
function withAsked(server) {
  const shown = findServer(server.id);
  return shown && asked.isOld(server.id, server.state.status) ? { ...server, state: shown.state } : server;
}

/** Shows a change at once, before the next list comes in. */
export function changeServer(id, change) {
  changes += 1;
  const server = findServer(id);
  if (server) Object.assign(server, change);
}

/** Sends a change of one server, like {icon: "sword"}. */
export async function sendChange(id, change, method = "PATCH", path = "") {
  const { server } = await api(method, `/api/mc/servers/${id}${path}`, change);
  changeServer(id, addUnsaved(server));
}

// ---- start and stop

export const isRunning = (server) => server.state.status === "running";

export async function startServer(id) {
  showStatus(id, "preparing");
  await asked.during(id, isOff, async () => {
    await saveSettings(); // it starts with the newest settings
    await power(id, "start");
  });
}

export async function stopServer(id, { force = false } = {}) {
  asked.forget(id);
  if (force) return power(id, "stop", { force });
  showStatus(id, "stopping");
  await asked.during(id, isOn, () => power(id, "stop", { force }));
}

const isOn = (status) => ["preparing", "starting", "running"].includes(status);

function showStatus(id, status) {
  window.cubeForget(id);
  const { state } = findServer(id);
  changeServer(id, { state: { ...state, status, step: "", progress: 0, stop_at: null } });
}

async function power(id, action, body) {
  try {
    await api("POST", `/api/mc/servers/${id}/${action}`, body);
  } finally {
    refresh();
  }
}

export async function restartServer(id) {
  await saveSettings();
  const { state } = findServer(id);
  // Then it is a stop and a start. The same as in ServerPower.restart().
  const needsOtherMachine = state.stale === "all" || !!state.bedrock;
  window.cubeForget(id);
  changeServer(id, {
    state: {
      ...state,
      status: needsOtherMachine ? "stopping" : "starting",
      step: "Restarting",
      progress: 0.05,
      stale: "",
    },
  });
  await asked.during(
    id,
    (status) => status === "running",
    () => power(id, "restart"),
  );
}

/** One hour more until the longest run is over. */
export async function addTime(id) {
  const { deadline } = await api("POST", `/api/mc/servers/${id}/more-time`);
  changeServer(id, { state: { ...findServer(id).state, deadline } });
}

// ---- delete

/** `isHidden`: it was never in a list, so nobody has to see it go. */
export async function deleteServer(server, { isHidden = false } = {}) {
  const copy = $state.snapshot(server);
  const index = Math.max(
    0,
    data.servers.findIndex(({ id }) => id === server.id),
  );
  deleting.set(server.id, { server: copy, index, isHidden });
  changeServer(server.id, { deleting: true });
  const longEnoughToSee = wait(isHidden ? 0 : 900);
  try {
    await api("DELETE", `/api/mc/servers/${server.id}`);
    await longEnoughToSee;
    forget(server.id);
    data.servers = data.servers.filter(({ id }) => id !== server.id);
  } catch (error) {
    await longEnoughToSee;
    changeServer(server.id, { deleting: false });
    throw error;
  } finally {
    deleting.delete(server.id);
    changes += 1;
    setTimeout(loadServers, 500); // after the card is faded away
  }
}

/** A new server with the same name has the same id, so nothing of the old one may stay. */
export function forget(id) {
  delete data.players[id];
  delete data.serverFiles[id];
  delete data.savedLogs[id];
  delete logs[id];
}

/** What you saw of the console of each server: id -> {text, next, start}. See server/Console.svelte. */
export const logs = {};
keep("logs", logs);

// ---- playit.gg

/** A running server gets playit.gg without a restart. This shows how far that is. */
export async function followNewPlayit(id) {
  const mark = (isNew) => {
    if (isNew) newPlayit.add(id);
    else newPlayit.delete(id);
    changeServer(id, { newPlayit: isNew });
  };
  mark(true);
  for (const end = Date.now() + 120_000; Date.now() < end;) {
    const { step, bedrock_step } = await api("POST", `/api/mc/servers/${id}/playit/check`).catch(() => ({}));
    await loadServers();
    if (["ready", "off", "bad_key"].includes(step) && bedrock_step !== "pending") break;
    await wait(2500);
  }
  // From here on the server itself tells how far it is.
  for (let i = 0; i < 80 && findServer(id)?.state.playit_step; i++) {
    mark(false);
    await wait(900);
    await loadServers();
  }
  mark(false);
}
