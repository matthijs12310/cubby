/** Which page is open. It is always the same as the address, so a refresh, the back button and bookmarks work:

      /                                    Home
      /#minecraft/my-server/settings       a tab of a server (without a tab: the console)
      /#minecraft/my-server/files/world    a folder of a server
      /#files/servers                      a folder
      /#playit                             the addresses of playit.gg
      /#desktop/windows                    a desktop */
import { switchServer } from "../server/switch-server.js";

const PAGES = ["home", "minecraft", "files", "playit", "desktop"];
const TABS = ["console", "players", "plugins", "backups", "files", "settings"];

export const page = $state(readAddress());

function readAddress() {
  const [name, ...rest] = location.hash.slice(1).split("/").filter(Boolean).map(decodeURIComponent);
  if (name === "files") return { name, serverId: "", tab: "", folder: rest.join("/") };
  if (name === "windows") return { name: "desktop", serverId: "windows", tab: "", folder: "" }; // old bookmarks
  if (name === "desktop") return { name, serverId: rest[0] ?? "", tab: "", folder: "" };
  if (name === "minecraft") {
    const [serverId = "", tab, ...folders] = rest;
    return {
      name,
      serverId,
      tab: TABS.includes(tab) ? tab : "console",
      folder: ["servers", serverId, ...(tab === "files" ? folders : [])].join("/"),
    };
  }
  return { name: PAGES.find((known) => known === name) ?? "home", serverId: "", tab: "", folder: "" };
}

const link = (...parts) => "#" + parts.filter(Boolean).map(encodeURIComponent).join("/");

export const linkTo = {
  home: () => location.pathname,
  playit: () => link("playit"),
  desktop: (id) => link("desktop", id),
  server: (id, tab) => link("minecraft", id, tab === "console" ? "" : tab),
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
