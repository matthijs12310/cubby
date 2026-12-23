/** The tabs of a server. They are above the page, and on a phone in the menu at the bottom. */
import { kindOf } from "../lib/minecraft.js";

export function tabsOf(server) {
  const { adds } = kindOf(server); // Vanilla has nothing to add
  return [
    { id: "console", name: "Console", icon: "code" },
    { id: "players", name: "Players", icon: "users" },
    adds && { id: "plugins", name: adds === "mods" ? "Mods" : "Plugins", icon: "plug" },
    { id: "backups", name: "Backups", icon: "archive" },
    { id: "logs", name: "Logs", icon: "log" },
    { id: "files", name: "Files", icon: "folder" },
    { id: "settings", name: "Settings", icon: "gear" },
  ].filter(Boolean);
}

/** The tab in the address, or the console when this server does not have it. */
export const currentTab = (server, tab) => (tabsOf(server).some(({ id }) => id === tab) ? tab : "console");

/** Someone is refused by the whitelist: there is a dot on Players. */
export const wantsToJoin = (server, players) => server.state.status === "running" && !!players?.asked?.length;
