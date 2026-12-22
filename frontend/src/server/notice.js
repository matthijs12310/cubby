/** What you must know about a server now, or "". */
import { dateAndTime } from "../lib/text.js";

/** Servers that did not answer Stop and were ended by force. Until the next start. */
const killed = new Set();

export function noticeOf({ id, state }) {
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
  return "";
}
