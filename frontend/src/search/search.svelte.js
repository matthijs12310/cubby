/** The search window: open or not, and what it finds. It is drawn by Search.svelte. */
import { flushSync } from "svelte";
import { help } from "../help/help.svelte.js";
import { data, isReady } from "../lib/data.svelte.js";
import { iconOf } from "../lib/desktops.svelte.js";
import { gameOf, kindOf } from "../lib/minecraft.js";
import { linkTo, open, page as openPage } from "../lib/page.svelte.js";
import { logOut } from "../lib/service-worker.js";
import { DESKTOP_STATUS, SERVER_STATUS, statusColor } from "../lib/text.js";
import { SETTINGS_PARTS } from "../server/settings/parts.js";
import { tabsOf } from "../server/tabs.js";
import { wizard } from "../wizard/wizard.svelte.js";

const MOST = 20;
/** Other words that people type for a tab. */
const TAB_WORDS = {
  console: "log command terminal start stop",
  players: "whitelist operator op ban kick",
  plugins: "mods addons modrinth",
  backups: "restore save download world",
  files: "folder upload download",
  logs: "old crash error history",
  settings: "change",
};

class Search {
  isOpen = $state(false);

  open() {
    flushSync(() => (this.isOpen = true)); // at once, or an iPhone does not show its keyboard
    help.load(); // the guides are in it too
  }
  close() {
    this.isOpen = false;
  }
}
export const search = new Search();

/** Everything there is: {id, name, detail, words, rank, go} and `server` or `icon`. A lower rank comes first.
    `isExtra`: only when you type something. */
function everything() {
  const servers = data.servers.filter((server) => isReady(server) || server.draft);
  return [
    ...servers.map((server) => ({
      id: `server ${server.id}`,
      name: server.name,
      server,
      color: server.draft ? null : statusColor(server.state.status),
      detail: server.draft ? "Not finished" : (SERVER_STATUS[server.state.status] ?? ""),
      words: `server ${gameOf(server)} ${kindOf(server).name}`,
      rank: 0,
      go: () => (server.draft ? wizard.open(server) : open(linkTo.server(server.id))),
    })),
    ...data.desktops.map((desktop) => ({
      id: `desktop ${desktop.id}`,
      name: desktop.name,
      icon: iconOf(desktop),
      color: statusColor(desktop.state.status),
      detail: DESKTOP_STATUS[desktop.state.status] ?? "",
      words: "desktop computer rdp windows linux devbox",
      rank: 0.1,
      go: () => open(linkTo.desktop(desktop.id)),
    })),
    page("Home", "home", linkTo.home, "money credit cost servers"),
    page("Connections", "link", linkTo.connections, "accounts external outside services"),
    page("playit", "link", linkTo.playit, "address tunnel agent connection group"),
    page("Railway", "bolt", linkTo.railway, "address join to start listener connection"),
    page("Files", "folder", linkTo.files, "volume upload download"),
    page("Move", "move", linkTo.move, "transfer account copy migrate another modal"),
    {
      id: "new",
      name: "New server",
      icon: "plus",
      words: "create add make desktop",
      rank: 0.3,
      go: () => wizard.open(),
    },
    ...servers.filter(isReady).flatMap((server) =>
      tabsOf(server).map(({ id, name, icon }) => ({
        id: `tab ${server.id} ${id}`,
        name,
        icon,
        detail: server.name,
        words: TAB_WORDS[id],
        rank: server.id === openPage.serverId ? 0.4 : 0.5, // of the open server first
        isExtra: true,
        go: () => open(linkTo.server(server.id, id)),
      })),
    ),
    ...servers.filter(isReady).flatMap((server) =>
      SETTINGS_PARTS.map(({ id, name, icon, words }) => ({
        id: `setting ${server.id} ${id}`,
        name,
        icon,
        detail: `${server.name}, settings`,
        words,
        rank: server.id === openPage.serverId ? 0.42 : 0.52,
        isExtra: true,
        go: () => open(linkTo.server(server.id, "settings", id)),
      })),
    ),
    ...(help.guides ?? []).map(({ name, icon }) => ({
      id: `guide ${name}`,
      name,
      icon,
      detail: "Guide",
      words: "help how",
      rank: 0.6,
      isExtra: true,
      go: () => help.show(name),
    })),
    { id: "out", name: "Log out", icon: "out", words: "sign leave", rank: 0.7, isExtra: true, go: logOut },
  ];
}

const page = (name, icon, address, words) => ({
  id: `page ${name}`,
  name,
  icon,
  words,
  rank: 0.2,
  go: () => open(address()),
});

const simple = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** What fits with the typed text, the best first. Every word must be somewhere. */
export function find(typed) {
  const all = everything();
  const text = simple(typed).trim();
  if (!text) return all.filter((item) => !item.isExtra).slice(0, MOST);
  const words = text.split(/\s+/);
  return all
    .map((item) => ({ item, points: pointsOf(item, text, words) }))
    .filter(({ points }) => points < Infinity)
    .sort((a, b) => a.points - b.points)
    .slice(0, MOST)
    .map(({ item }) => item);
}

/** Less is better. The points of each word count: at the start of the name, at the start of a word, somewhere, or
    only in the other words. */
function pointsOf(item, text, words) {
  const name = simple(item.name);
  const others = simple(`${item.detail ?? ""} ${item.words ?? ""}`);
  let points = item.rank;
  if (name === text) return points - 1;
  for (const word of words) {
    if (name.startsWith(word)) points += 0;
    else if (name.includes(` ${word}`)) points += 1;
    else if (name.includes(word)) points += 2;
    else if (others.split(/\s+/).some((other) => other.startsWith(word))) points += 3;
    else return Infinity;
  }
  return points;
}
