/** Settings of a server are saved by themselves, a moment after you change them.
    A change shows at once: it stays on the screen until Modal has it (addUnsaved). */
import { api } from "./api.js";
import { data } from "./data.svelte.js";
import { Message } from "./message.svelte.js";
import { changeServer, isRunning, loadServers } from "./servers.svelte.js";

/** Not sent yet: {id, change} */
let unsaved = null;
/** Could not be sent, while you were already changing another server: id -> change */
const failed = {};
/** On its way to Modal. */
let sending = null;
let timer;
/** Changes are sent one after the other. */
let queue = Promise.resolve();

/** An error about a server without a better place. Shows at the top of its page, and on Home. */
export const serverMessage = new Message();

/** `change` is like {idle_min: 5} or {props: {pvp: true}}. */
export function changeSettings(server, change, { waitMs = 300 } = {}) {
  if (unsaved && unsaved.id !== server.id) saveSettings();
  unsaved = { id: server.id, change: merge(unsaved?.change ?? failed[server.id] ?? {}, change) };
  delete failed[server.id];
  changeServer(server.id, change.props ? { ...change, props: { ...server.props, ...change.props } } : change);
  clearTimeout(timer);
  timer = setTimeout(saveSettings, waitMs);
}

const merge = (old, change) => {
  const both = { ...old, ...change };
  if (change.props) both.props = { ...old.props, ...change.props };
  return both;
};

/** Puts your changes over what Modal knows. */
export function addUnsaved(server) {
  if (failed[server.id]) server = merge(server, failed[server.id]);
  for (const part of [sending, unsaved]) if (part?.id === server.id) server = merge(server, part.change);
  return server;
}

/** Sends the changes now, and waits until all of them are saved. */
export function saveSettings() {
  clearTimeout(timer);
  const parts = Object.entries(failed).map(([id, change]) => ({ id, change }));
  for (const { id } of parts) delete failed[id];
  if (unsaved) parts.push(unsaved);
  unsaved = null;
  for (const part of parts) queue = queue.then(() => send(part));
  return queue;
}

async function send(part) {
  sending = part;
  try {
    const { server } = await api("PATCH", `/api/mc/servers/${part.id}`, part.change);
    sending = null;
    changeServer(part.id, addUnsaved(server));
    const now = data.servers.find(({ id }) => id === part.id);
    if (now && isRunning(now)) loadServers(); // does it need a restart now?
  } catch (error) {
    sending = null;
    // Try again together with the next change.
    if (!unsaved) unsaved = part;
    else if (unsaved.id === part.id) unsaved.change = merge(part.change, unsaved.change);
    else failed[part.id] = merge(part.change, failed[part.id] ?? {});
    serverMessage.error(`Not saved: ${error.message}`);
  }
}

/** The server is being deleted: its changes do not matter any more. */
export function dropUnsaved(id) {
  delete failed[id];
  if (unsaved?.id !== id) return;
  clearTimeout(timer);
  unsaved = null;
}

// The page closes or goes to the background.
document.addEventListener("visibilitychange", () => document.hidden && saveSettings());
