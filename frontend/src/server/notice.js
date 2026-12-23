/** What you must know about a server now, or "". */
import { ADDRESSES, isBedrock, joinNow } from "../lib/minecraft.js";
import { dateAndTime } from "../lib/text.js";
import { playitProgress } from "./playit-progress.js";

/** Servers that did not answer Stop and were ended by force. Until the next start. */
const killed = new Set();

export function noticeOf(server) {
  const { id, state } = server;
  const { status, moved } = state;
  if (state.killed) killed.add(id);
  else if (["preparing", "starting", "running"].includes(status)) killed.delete(id);

  if (killed.has(id) && ["stopping", "stopped"].includes(status))
    return "The server did not answer and was ended by force. The last minutes may be lost.";
  if (status === "stopping" && state.stop_at && state.now - state.stop_at > 30)
    return `Still saving. It is ended by itself after ${state.stop_limit} s.`;
  if (status === "error" && state.error) return state.error;
  if (state.address_problem) return state.address_problem;
  if (moved?.now)
    return "Modal moves this server to another machine. The world is saved, and it is back in 1-2 minutes.";
  if (moved && status !== "stopped") {
    const result = moved.saved ? "The world was saved." : "The last minutes may be lost.";
    return `Modal moved this server on ${dateAndTime(moved.at)}. ${result}`;
  }
  if (status !== "running" || playitProgress(server)) return "";
  const isNew = Date.now() / 1000 - (state.ready_at || 0) < 60; // the address can still come
  if (joinNow(server).isInstead && !isNew) {
    const { name } = ADDRESSES.find((address) => address.id === server.address);
    return `The address of ${name} does not work now. Friends can use the one of Modal, it changes at each start.`;
  }
  if (isBedrock(server) && !joinNow(server).address)
    return "Nobody can join yet. This server needs an address of playit.gg, see Settings.";
  return "";
}
