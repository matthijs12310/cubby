/** The files on the Volume: load a folder, upload and delete. */
import { SvelteSet } from "svelte/reactivity";
import { api, wait } from "../lib/api.js";
import { keep } from "../lib/remember.js";

const AT_ONCE = 3;

/** Folder -> its files and folders {name, dir, size, mtime}, so a folder that you know opens at once. */
export const folders = $state({});
keep("folders", folders);
/** What is being uploaded: {path, folder, name, size, part, isDone}. `part` goes from 0 to 1. */
export const uploads = $state([]);
/** Paths that are being deleted. */
export const deleting = new SvelteSet();

const urlOf = (path) => `/api/files?path=${encodeURIComponent(path)}`;
export const downloadUrl = (path) => `/api/files/download?path=${encodeURIComponent(path)}`;
export const inFolder = (folder, name) => (folder ? `${folder}/${name}` : name);

export async function loadFolder(folder) {
  folders[folder] = (await api("GET", urlOf(folder))).items;
}

export async function deleteFile(folder, name) {
  const path = inFolder(folder, name);
  deleting.add(path);
  try {
    await Promise.all([api("DELETE", urlOf(path)), wait(700)]); // long enough to see what happens
    folders[folder] = folders[folder].filter((item) => item.name !== name);
  } finally {
    deleting.delete(path);
  }
}

/** `onerror` gets a text for every file that did not work. */
export async function uploadFiles(files, folder, onerror) {
  const waiting = [...files].filter(({ name }) => !isUploading(inFolder(folder, name)));
  for (const { name, size } of waiting)
    uploads.push({ path: inFolder(folder, name), folder, name, size, part: 0, isDone: false });

  async function sendNext() {
    while (waiting.length) {
      const file = waiting.shift();
      await upload(file, folder).catch((error) => onerror(`${file.name}: ${error.message}`));
    }
  }
  await Promise.all(Array.from({ length: AT_ONCE }, sendNext));
}

const isUploading = (path) => uploads.some((upload) => upload.path === path);

async function upload(file, folder) {
  const path = inFolder(folder, file.name);
  const row = uploads.find((upload) => upload.path === path);
  try {
    await Promise.all([send(path, file, (part) => (row.part = part * 0.95)), wait(500)]);
    row.part = 1;
    row.isDone = true;
    await wait(500);
    addToFolder(folder, { name: file.name, dir: false, size: file.size, mtime: Date.now() / 1000 });
  } finally {
    uploads.splice(uploads.indexOf(row), 1);
  }
}

function addToFolder(folder, file) {
  const others = (folders[folder] ?? []).filter(({ name }) => name !== file.name);
  const byName = (a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase());
  folders[folder] = [...others, file].sort((a, b) => b.dir - a.dir || byName(a, b));
}

/** With XMLHttpRequest, because fetch can't tell how far an upload is. */
const send = (path, file, onprogress) =>
  new Promise((done, fail) => {
    const request = new XMLHttpRequest();
    request.open("PUT", urlOf(path));
    request.upload.onprogress = ({ loaded, total }) => onprogress(loaded / (total || 1));
    request.onload = () => {
      if (request.status === 200) return done();
      let answer = {};
      try {
        answer = JSON.parse(request.responseText);
      } catch {
        // not our answer
      }
      fail(new Error(answer.error || `Error ${request.status}`));
    };
    request.onerror = () => fail(new Error("No connection"));
    request.send(file);
  });

// Closing the page stops an upload.
addEventListener("beforeunload", (event) => {
  if (uploads.length) event.preventDefault();
});
