/** Make a backup, and import a world. Both go on while you look at something else. */
import { api, wait } from "../../lib/api.js";
import { uploadWorld } from "../../lib/upload-world.js";
import { loadServerFiles } from "../plugins/plugins.svelte.js";

/** Server id -> percent, or "done" for a moment. */
export const backupProgress = $state({});

export async function makeBackup(id) {
  backupProgress[id] = 1;
  try {
    await api("POST", `/api/mc/servers/${id}/backup`);
  } catch (error) {
    delete backupProgress[id];
    throw error;
  }
  await followBackup(id, { isMine: true });
}

/** Shows how far a backup is, also one that was started before a refresh. */
export async function followBackup(id, { isMine = false } = {}) {
  if (id in backupProgress && !isMine) return;
  let isBusy = isMine;
  try {
    for (;;) {
      const { percent, error } = await askPercent(id);
      if (error && isBusy) throw new Error(error);
      if (!percent) break;
      isBusy = true;
      backupProgress[id] = percent;
      await wait(1000);
    }
  } catch (error) {
    delete backupProgress[id];
    if (isBusy) throw error;
    return;
  }
  if (!isBusy) return;
  backupProgress[id] = "done";
  setTimeout(() => backupProgress[id] === "done" && delete backupProgress[id], 1800);
  await loadServerFiles(id);
}

async function askPercent(id) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await api("GET", `/api/mc/servers/${id}/backup`);
    } catch (error) {
      if (attempt >= 5) throw error;
      await wait(2000);
    }
  }
}

// ---- import a world. It comes in as a backup.

/** Server id -> what it is doing, or how it ended. */
export const importText = $state({});
export const importing = $state({ id: "" });

export async function importWorld(id, file) {
  importing.id = id;
  try {
    const { version } = await uploadWorld(file, id, {
      onprogress: (percent) => (importText[id] = `Uploading ${percent}%, keep this page open`),
      onchecking: () => (importText[id] = "Checking the world…"),
    });
    const kind = version ? ` (Minecraft ${version})` : "";
    importText[id] = `Imported${kind}. Press Restore next to it to use it.`;
  } catch (error) {
    importText[id] = `Import failed: ${error.message}`;
  } finally {
    importing.id = "";
  }
  await loadServerFiles(id);
}
