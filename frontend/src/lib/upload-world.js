/** Import a world. It is sent in parts, so large files and slow connections work. Modal makes a backup of it. */
import { api, wait } from "./api.js";

const PART_BYTES = 8 * 1024 * 1024; // the same as in dashboard/routes/world_import.py
const MAX_BYTES = 10 * 1024 ** 3;
const AT_ONCE = 3;
const TRIES = 3;

let isBusy = false;

/** Why this file can not be a world, or "". */
export function zipProblem(file) {
  if (!/\.zip$/i.test(file.name)) return "Choose a .zip file";
  if (file.size > MAX_BYTES) return "The file is larger than 10 GB";
  return "";
}

/** Gives {name, version}: the name of the new backup, and the Minecraft version of the world. */
export async function uploadWorld(file, serverId, { onprogress, onchecking }) {
  if (isBusy) throw new Error("An import is already running.");
  isBusy = true;
  addEventListener("beforeunload", askToStay);
  try {
    const url = `/api/mc/servers/${serverId}/import/${newUploadId()}`;
    const parts = await sendParts(file, url, onprogress);
    removeEventListener("beforeunload", askToStay); // from here on it goes on without this page
    onchecking();
    const { call } = await api("POST", url, { parts });
    return await resultOf(`/api/mc/servers/${serverId}/import/${call}`);
  } finally {
    removeEventListener("beforeunload", askToStay);
    isBusy = false;
  }
}

/** Closing the page stops the upload. */
const askToStay = (event) => event.preventDefault();

function newUploadId() {
  const bytes = crypto.getRandomValues(new Uint8Array(8));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function sendParts(file, url, onprogress) {
  const parts = Math.max(1, Math.ceil(file.size / PART_BYTES));
  let next = 0;
  let done = 0;
  onprogress(0);

  async function sendNext() {
    while (next < parts) {
      const part = next++;
      try {
        await sendPart(`${url}/${part}`, file.slice(part * PART_BYTES, (part + 1) * PART_BYTES));
      } catch (error) {
        next = parts; // the others stop too
        throw error;
      }
      done += 1;
      onprogress(Math.round((done / parts) * 100));
    }
  }
  await Promise.all(Array.from({ length: AT_ONCE }, sendNext));
  return parts;
}

async function sendPart(url, bytes) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await api("PUT", url, undefined, bytes);
    } catch (error) {
      if (attempt >= TRIES) throw error;
      await wait(1500 * attempt);
    }
  }
}

async function resultOf(url) {
  let failed = 0;
  for (;;) {
    await wait(2000);
    try {
      const answer = await api("GET", url);
      if (!answer.busy) return answer;
      failed = 0;
    } catch (error) {
      // TypeError: this device has no internet for a moment. The import goes on.
      if (!(error instanceof TypeError) || ++failed > 60) throw error;
    }
  }
}
