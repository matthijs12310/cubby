/** Makes the cards on Home from the data: what a card says, for a server and for a desktop.

    A card has: key, name, link, status, color, costs (null when it is off), address, and power (for PowerButton). */
import { isStopping, sizeOf } from "../lib/desktops.svelte.js";
import { joinNow } from "../lib/minecraft.js";
import { linkTo } from "../lib/page.svelte.js";
import { desktopPower, isOff, serverPower } from "../lib/power.js";
import { DESKTOP_STATUS, SERVER_STATUS, statusColor, timeSince } from "../lib/text.js";

export function serverCard(server) {
  const { state } = server;
  const card = { key: server.id, server, name: server.name, link: linkTo.server(server.id) };
  if (server.deleting) {
    const off = { power: "off" };
    return { ...card, status: "Deleting", color: "bad", deleting: true, draft: server.draft, power: off };
  }
  if (server.draft) return { ...card, status: "Not finished", color: "", draft: true };

  return {
    ...card,
    status: serverText(state),
    color: statusColor(state.status),
    costs: isOff(state.status) ? null : server.cost_hour,
    address: isTestingPlayit(server) ? "" : joinNow(server).address,
    power: serverPower(state),
  };
}

function serverText({ status, step, error, players }) {
  if (status === "error" && error) return error;
  if (status === "running") return players?.length ? `${players.length} playing` : "Nobody is playing";
  return (!isOff(status) && step) || SERVER_STATUS[status] || status;
}

/** A new playit.gg address does not work yet in the first seconds. */
const isTestingPlayit = (server) =>
  server.address === "playit" && (server.newPlayit || !!server.state.playit_step);

export function desktopCard(desktop) {
  const { id, name, state } = desktop;
  const { status } = state;
  const size = sizeOf(isOff(status) ? desktop : { ...desktop, size: state.size ?? desktop.size });
  return {
    key: `desktop ${id}`,
    desktop,
    name,
    link: linkTo.desktop(id),
    status: desktopText(state),
    color: statusColor(status),
    costs: isOff(status) ? null : (size?.cost_hour ?? { low: 0, high: 0 }),
    power: desktopPower(state, isStopping(id)),
  };
}

function desktopText({ status, step, error, ready_at }) {
  if (status === "error" && error) return error;
  if (status === "running" && ready_at) return `On for ${timeSince(ready_at)}`;
  return (status === "starting" && step) || DESKTOP_STATUS[status] || status;
}
