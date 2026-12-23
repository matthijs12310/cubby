/** Moving everything to another Modal account. The steps are in dashboard/moving.py and servers/move.py. */
import { api } from "./api.js";
import { screen } from "./screen.svelte.js";
import { loadServers } from "./servers.svelte.js";

export const move = $state({
  loaded: false,
  /** Why it could not be loaded. */
  problem: "",
  /** This is the old Cubby: {step: "start", "code", "copying" or "done", to} */
  sending: { step: "start" },
  /** This is the new Cubby: {step: "start", "ready", "copying", "done" or "error", what, at, problem} */
  receiving: { step: "start" },
  /** Bytes of everything here, for the costs. null: not known yet. */
  size: null,
  isCounting: false,
  /** The code. Only this tab knows it. */
  code: "",
});

/** What a move costs about, in dollars. Both accounts have a small computer on while it copies: together $0.24 an hour.
    We count with 25 MB per second and one minute extra. */
export function costOfMove(bytes) {
  const hours = (bytes / 25e6 + 60) / 3600;
  return Math.max(0.01, hours * 0.24);
}

/** Goes up with every change here, so an older answer is not shown. */
let changes = 0;

export async function loadMove() {
  const changesBefore = changes;
  try {
    const answer = await api("GET", "/api/move");
    if (changesBefore === changes) show(answer);
  } catch (error) {
    if (!move.loaded) move.problem = error.message;
  }
}

function show({ sending, receiving }) {
  const isJustDone = receiving.step === "done" && move.receiving.step === "copying";
  if (sending.step !== "code") move.code = "";
  Object.assign(move, { sending, receiving, loaded: true, problem: "" });
  if (isJustDone) loadServers();
}

/** Not a problem when it does not work: then the page shows an example. */
export async function loadSize() {
  move.isCounting = true;
  const { size } = await api("GET", "/api/move/size").catch(() => ({}));
  move.size = size ?? move.size;
  move.isCounting = false;
}

let timer;
let isFollowing = false;
const isBusy = () => ["code", "copying"].includes(move.sending.step) || move.receiving.step === "copying";

function askLater() {
  clearTimeout(timer);
  if (isFollowing) timer = setTimeout(ask, isBusy() ? 1500 : 10_000);
}
async function ask() {
  if (screen.isVisible) await loadMove();
  askLater();
}

/** Asks again and again, sooner while something happens. Gives a function that stops it. */
export function followMove() {
  isFollowing = true;
  loadSize();
  ask();
  return () => {
    isFollowing = false;
    clearTimeout(timer);
  };
}

async function change(method, path, body) {
  changes += 1;
  const answer = await api(method, path, body);
  changes += 1;
  if (answer.receiving) show(answer);
  else await loadMove();
  askLater();
  return answer;
}

export async function makeCode() {
  const { code } = await change("POST", "/api/move/code");
  move.code = code;
}
/** Also after the move, to use this Cubby again. */
export async function stopSending() {
  await change("DELETE", "/api/move/code");
  await loadServers();
}
export const look = (code) => change("POST", "/api/move/look", { code, origin: location.origin });
export const startMove = () => change("POST", "/api/move");
export const stopMove = () => change("DELETE", "/api/move");
