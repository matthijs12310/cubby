/** What you must know about a server now: {kind, title, text, link: {name, href}, close} for a Notice, or null.
    `close` is a function: only news that you can put away has it. */
import { ADDRESSES, isBedrock, joinNow } from "../lib/minecraft.js";
import { linkTo } from "../lib/page.svelte.js";
import { dateAndTime } from "../lib/text.js";
import { playitProgress } from "./playit-progress.js";
import { closeMove, isMoveSeen } from "./seen-moves.svelte.js";

/** Servers that did not answer Stop and were ended by force. Until the next start. */
const killed = new Set();

export function noticeOf(server) {
  const { id, state } = server;
  const { status, moved } = state;
  if (state.killed) killed.add(id);
  else if (["preparing", "starting", "running"].includes(status)) killed.delete(id);

  if (killed.has(id) && ["stopping", "stopped"].includes(status))
    return {
      kind: "bad",
      title: "The server was ended by force",
      text: "It did not answer. The last minutes may be lost.",
    };
  if (status === "stopping" && state.stop_at && state.now - state.stop_at > 30)
    return {
      kind: "info",
      title: "Still saving",
      text: `It is ended by itself after ${state.stop_limit} s.`,
    };
  if (status === "error" && state.error) return { kind: "bad", ...inParts(state.error, id) };
  if (state.address_problem) return { kind: "warn", ...inParts(state.address_problem, id) };
  if (moved?.now)
    return {
      kind: "warn",
      title: "Modal moves this server to another machine",
      text: "The world is saved. It is back in 1-2 minutes.",
    };
  if (moved && status !== "stopped" && !isMoveSeen(id, moved.at))
    return {
      kind: "info",
      title: `Modal moved this server on ${dateAndTime(moved.at)}`,
      text: moved.saved ? "The world was saved." : "The last minutes may be lost.",
      close: () => closeMove(id, moved.at),
    };
  if (status !== "running" || playitProgress(server)) return null;
  const isNew = Date.now() / 1000 - (state.ready_at || 0) < 60; // the address can still come
  if (joinNow(server).isInstead && !isNew) {
    const { name } = ADDRESSES.find((address) => address.id === server.address);
    return {
      kind: "warn",
      title: `The address of ${name} does not work now`,
      text: "Friends can use the one of Modal. It changes at each start.",
      link: server.address === "playit" ? { name: "Open playit", href: linkTo.playit() } : null,
    };
  }
  if (isBedrock(server) && !joinNow(server).address)
    return {
      kind: "warn",
      title: "Nobody can join yet",
      text: "This server needs an address of playit.gg.",
      link: { name: "Settings", href: linkTo.server(id, "settings", "address") },
    };
  return null;
}

/** The first sentence is the title. The link goes to the place where you solve it. */
function inParts(problem, id) {
  const [, title, text = ""] = problem.match(/^(.+?)[.]\s+(.+)$/s) ?? ["", problem.replace(/[.]$/, "")];
  let link = null;
  if (/playit page/i.test(problem)) link = { name: "Open playit", href: linkTo.playit() };
  else if (/settings/i.test(problem)) link = { name: "Settings", href: linkTo.server(id, "settings") };
  else if (/\blog\b/i.test(problem)) link = { name: "See the log", href: linkTo.server(id, "console") };
  return { title, text, link };
}
