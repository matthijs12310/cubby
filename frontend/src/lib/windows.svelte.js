/** The Windows VPS: load its status, start and stop it. */
import { api } from "./api.js";
import { data } from "./data.svelte.js";
import { refresh } from "./refresh.js";

const FORCE_AFTER_MS = 60_000;

/** For the next start. They are kept in this browser. */
export const windowsSettings = $state({
  idleMinutes: localStorage.mcg_win_idle ?? "15",
  maxHours: localStorage.mcg_win_maxh ?? "8",
  keepFiles: localStorage.mcg_win_keep !== "0",
  /** Keep the apps open. This needs the files too. */
  keepApps: localStorage.mcg_win_fast === "1" && localStorage.mcg_win_keep !== "0",
});
data.windowsSize = localStorage.mcg_win_size ?? "s";

export function changeWindowsSettings(change) {
  if (change.keepApps) change.keepFiles = true;
  if (change.keepFiles === false) change.keepApps = false;
  Object.assign(windowsSettings, change);
  localStorage.mcg_win_idle = windowsSettings.idleMinutes;
  localStorage.mcg_win_maxh = windowsSettings.maxHours;
  localStorage.mcg_win_keep = windowsSettings.keepFiles ? "1" : "0";
  localStorage.mcg_win_fast = windowsSettings.keepApps ? "1" : "0";
}

export function pickWindowsSize(size) {
  data.windowsSize = localStorage.mcg_win_size = size;
}

/** When Stop was pressed, or when we first saw it saving. */
let stoppingSince = 0;

export async function loadWindows() {
  try {
    const { state } = await api("GET", "/api/win/status");
    show(state);
    data.windowsProblem = "";
  } catch (error) {
    data.windowsProblem = error.message;
  }
  data.isWindowsReal = true;
}

function show(state) {
  data.windows = state;
  if (["stopped", "error"].includes(state.status)) stoppingSince = 0;
  else if (state.status === "saving") stoppingSince ||= Date.now();
  data.windowsStopping = !!stoppingSince;
}

/** Saving takes too long: then you can force it. */
export const canForceStop = () => !!stoppingSince && Date.now() - stoppingSince > FORCE_AFTER_MS;

export async function startWindows() {
  show({ ...data.windows, status: "starting", step: "", progress: 0 });
  try {
    const { state } = await api("POST", "/api/win/start", {
      size: data.windowsSize,
      idle_min: Number(windowsSettings.idleMinutes),
      max_hours: Number(windowsSettings.maxHours),
      keep_disk: windowsSettings.keepFiles,
      fast_resume: windowsSettings.keepApps,
    });
    show({ ...data.windows, ...state });
  } finally {
    refresh();
  }
}

export async function stopWindows({ force = false } = {}) {
  stoppingSince ||= Date.now();
  data.windowsStopping = true;
  try {
    await api("POST", "/api/win/stop", { force });
  } catch (error) {
    stoppingSince = 0;
    throw error;
  } finally {
    refresh();
  }
}
