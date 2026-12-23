/** Plugins and mods: the list of installed files, search on Modrinth, install, update and delete. */
import { SvelteMap, SvelteSet } from "svelte/reactivity";
import { api, wait } from "../../lib/api.js";
import { data } from "../../lib/data.svelte.js";
import { keep } from "../../lib/remember.js";

/** {plugins, backups, extras}: the Backups tab uses the same answer. */
export async function loadServerFiles(id) {
  const { plugins, backups, extras = [] } = await api("GET", `/api/mc/servers/${id}/files`);
  data.serverFiles[id] = { plugins, backups, extras };
}

/** Files that are being deleted: "server/plugins/file" or "server/backups/file". */
export const deleting = new SvelteSet();

/** `folder` is "plugins" or "backups". */
export async function deleteServerFile(id, folder, name) {
  const path = `${id}/${folder}/${name}`;
  deleting.add(path);
  try {
    await Promise.all([
      api("DELETE", `/api/mc/servers/${id}/${folder}/${encodeURIComponent(name)}`),
      wait(900), // long enough to see what happens
    ]);
    const files = data.serverFiles[id];
    files[folder] = files[folder].filter((file) => file.name !== name);
  } finally {
    deleting.delete(path);
  }
}

// ---- install

/** Id of the plugin, or name of the file -> {name, part, isDone}. The row fills up. */
export const adding = new SvelteMap();
/** The check mark of the last one pops in. */
export const lastAdded = $state({ id: "" });

/** `names` is a list of [id, name]. `send` does the work. */
async function add(serverId, names, send) {
  for (const [id, name] of names) adding.set(id, { name, part: 0.9, isDone: false });
  try {
    await Promise.all([send(), wait(700)]);
    for (const [id, name] of names) adding.set(id, { name, part: 1, isDone: true });
    await wait(500);
    await loadServerFiles(serverId);
  } finally {
    for (const [id] of names) adding.delete(id);
  }
}

export async function installPlugin(serverId, { id, title }) {
  await add(serverId, [[id, title]], () =>
    api("POST", `/api/mc/servers/${serverId}/plugins/install`, { id }),
  );
  lastAdded.id = id;
  delete updates[serverId]; // this can be the newer version
}

const MOST_BYTES = 64 * 1024 * 1024;

export async function uploadPlugins(serverId, files) {
  const tooBig = files.find((file) => file.size > MOST_BYTES);
  if (tooBig) throw new Error(`${tooBig.name} is larger than 64 MB`);
  await add(
    serverId,
    files.map((file) => [file.name, file.name]),
    async () => {
      for (const file of files) {
        const url = `/api/mc/servers/${serverId}/plugins/${encodeURIComponent(file.name)}`;
        await api("PUT", url, undefined, file);
      }
    },
  );
}

// ---- updates

/** Server id -> {file name: newer version} */
export const updates = $state({});

/** Gives a text about plugins that do not work on this version of Minecraft, or "". */
export async function checkUpdates(serverId) {
  const { plugins, version } = await api("GET", `/api/mc/servers/${serverId}/plugins/updates`);
  updates[serverId] = Object.fromEntries(
    plugins.filter((plugin) => plugin.update).map((plugin) => [plugin.file, plugin.new]),
  );
  const notMade = plugins.filter((plugin) => !plugin.new).map((plugin) => plugin.title);
  return notMade.length ? `Not made for Minecraft ${version}: ${notMade.join(", ")}` : "";
}

// ---- search

/** What was found the last time. It stays while you look at another tab. */
export const finder = $state({ serverId: "", text: "", results: [], problem: "", isBusy: false, round: 0 });
keep("finder", finder);

export async function findPlugins(serverId) {
  if (finder.serverId !== serverId) Object.assign(finder, { serverId, text: "", results: [], problem: "" });
  finder.isBusy = true;
  try {
    const url = `/api/mc/servers/${serverId}/plugins/search?q=${encodeURIComponent(finder.text.trim())}`;
    const { results, version } = await api("GET", url);
    if (finder.serverId !== serverId) return;
    finder.results = results;
    finder.problem = results.length ? "" : `Nothing for ${version}`;
  } catch (error) {
    if (finder.serverId !== serverId) return;
    finder.results = [];
    finder.problem = error.message;
  }
  finder.round += 1;
  finder.isBusy = false;
}
