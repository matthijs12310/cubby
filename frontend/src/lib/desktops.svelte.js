/** The desktops (Windows and Linux) and the devboxes, which work the same: load them, start, stop, change and delete. */
import { api } from "./api.js";
import { Asked } from "./asked.js";
import { data } from "./data.svelte.js";
import { linkTo, open } from "./page.svelte.js";
import { isOff } from "./power.js";
import { refresh } from "./refresh.js";

const FORCE_AFTER_MS = 60_000;

export const findDesktop = (id) => data.desktops.find((desktop) => desktop.id === id);
export const systemOf = (id) => data.systems.find((system) => system.id === id);
export const sizeOf = ({ system, size }) => systemOf(system)?.sizes.find(({ id }) => id === size);

export const isDevbox = ({ system }) => system === "devbox";
export const iconOf = (desktop) => (isDevbox(desktop) ? "code" : "monitor");

/** "Ubuntu, KDE Plasma" */
export function systemName({ system: id, look }) {
  const system = systemOf(id);
  const lookName = system?.looks.find((one) => one.id === look)?.name;
  return [system?.name ?? id, lookName].filter(Boolean).join(", ");
}

/** Desktop id -> when Stop was pressed, or when we first saw it saving. */
const stoppingSince = $state({});
export const isStopping = (id) => !!stoppingSince[id];
/** Saving takes too long: then you can force it. */
export const canForceStop = (id) => isStopping(id) && Date.now() - stoppingSince[id] > FORCE_AFTER_MS;

function noteStopping({ id, state }) {
  if (["stopped", "error"].includes(state.status)) delete stoppingSince[id];
  else if (state.status === "saving") stoppingSince[id] ||= Date.now();
}

/** Desktops where Start is just pressed. */
const asked = new Asked();

/** Changes that are not saved yet: desktop id -> how many. Until then the list from Modal has the old settings. */
const saving = {};

export async function loadDesktops() {
  try {
    const { desktops, systems, region } = await api("GET", "/api/desktops");
    desktops.forEach(noteStopping);
    data.desktops = desktops.map((desktop) => {
      const shown = findDesktop(desktop.id);
      const state = shown && asked.isOld(desktop.id, desktop.state.status) ? shown.state : desktop.state;
      return { ...(saving[desktop.id] ? shown : desktop), state };
    });
    data.systems = systems;
    data.region = region;
    data.desktopsProblem = "";
  } catch (error) {
    data.desktopsProblem = error.message;
  }
  data.areDesktopsReal = true;
}

function show(id, change) {
  data.desktops = data.desktops.map((desktop) => (desktop.id === id ? { ...desktop, ...change } : desktop));
}

export async function changeDesktop(id, change) {
  if (change.keep_apps) change.keep_files = true;
  if (change.keep_files === false) change.keep_apps = false;
  show(id, change);
  saving[id] = (saving[id] ?? 0) + 1;
  try {
    await api("PATCH", `/api/desktops/${id}`, change);
  } finally {
    saving[id] -= 1;
  }
}

export async function startDesktop(id) {
  delete stoppingSince[id];
  show(id, { state: { ...findDesktop(id).state, status: "starting", step: "", progress: 0 } });
  try {
    await asked.during(id, isOff, () => api("POST", `/api/desktops/${id}/start`));
  } finally {
    refresh();
  }
}

export async function stopDesktop(id, { force = false } = {}) {
  asked.forget(id);
  stoppingSince[id] ||= Date.now();
  try {
    await api("POST", `/api/desktops/${id}/stop`, { force });
  } catch (error) {
    delete stoppingSince[id];
    throw error;
  } finally {
    refresh();
  }
}

export async function deleteDesktop(id) {
  await api("DELETE", `/api/desktops/${id}`);
  open(linkTo.home());
  data.desktops = data.desktops.filter((desktop) => desktop.id !== id);
}
