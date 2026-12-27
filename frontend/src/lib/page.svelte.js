/** Which page is open. It is always the same as the address, so a refresh, the back button and bookmarks work:

      /                                    Home
      /#minecraft/my-server/settings       a tab of a server (without a tab: the console)
      /#minecraft/my-server/settings/size  a part of the settings, or one of the logs
      /#minecraft/my-server/files/world    a folder of a server
      /#files/servers                      a folder
      /#connections                        the accounts outside of Modal
      /#playit                             the addresses of playit.gg
      /#railway                            the addresses that start a server
      /#move                               to another Modal account
      /#desktop/windows                    a desktop */
import { switchServer } from "../server/switch-server.js";

const PAGES = ["home", "minecraft", "files", "connections", "playit", "railway", "move", "desktop"];
const TABS = ["console", "players", "plugins", "backups", "logs", "files", "settings"];

export const page = $state(readAddress());

function decoded(part) {
  try {
    return decodeURIComponent(part);
  } catch {
    return part; // a broken link
  }
}

function readAddress() {
  const base = { serverId: "", tab: "", part: "", folder: "" };
  const [name, ...rest] = location.hash.slice(1).split("/").filter(Boolean).map(decoded);
  if (name === "files") return { ...base, name, folder: rest.join("/") };
  if (name === "windows") return { ...base, name: "desktop", serverId: "windows" }; // old bookmarks
  if (name === "desktop") return { ...base, name, serverId: rest[0] ?? "" };
  if (name === "minecraft") {
    const [serverId = "", tab, ...folders] = rest;
    return {
      name,
      serverId,
      tab: TABS.includes(tab) ? tab : "console",
      part: ["settings", "logs"].includes(tab) ? (folders[0] ?? "") : "",
      folder: ["servers", serverId, ...(tab === "files" ? folders : [])].join("/"),
    };
  }
  return { ...base, name: PAGES.find((known) => known === name) ?? "home" };
}

/** Also when you look at one of the accounts. */
export const isAtConnections = () => ["connections", "playit", "railway"].includes(page.name);

const link = (...parts) => "#" + parts.filter(Boolean).map(encodeURIComponent).join("/");

export const linkTo = {
  home: () => location.pathname,
  connections: () => link("connections"),
  playit: () => link("playit"),
  railway: () => link("railway"),
  move: () => link("move"),
  desktop: (id) => link("desktop", id),
  /** `part`: of the settings or the logs. */
  server: (id, tab, part) => link("minecraft", id, tab === "console" ? "" : tab, part),
  /** `folder` is like "servers/my-server/world". */
  files: (folder = "") => link("files", ...folder.split("/")),
  serverFiles: (folder) => {
    const [, id, ...rest] = folder.split("/");
    return link("minecraft", id, "files", ...rest);
  },
};

/** `replace`: the back button does not come back to the page that was open. */
export function open(address, { replace = false } = {}) {
  if (replace) history.replaceState(null, "", address);
  else history.pushState(null, "", address);
  show();
}

function show() {
  const next = readAddress();
  const isOtherServer =
    page.name === "minecraft" && next.name === "minecraft" && page.serverId !== next.serverId;
  const change = () => Object.assign(page, next);
  if (isOtherServer && page.serverId) switchServer(change);
  else change();
}

// The back button, and links.
addEventListener("popstate", show);
