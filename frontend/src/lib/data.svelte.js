/** What the page shows. Every part that uses something in here changes by itself when it changes. */
export const data = $state({
  /** There is a list of servers to show. */
  loaded: false,
  /** The servers and desktops come from Modal now, and not from what this tab remembered (remember.js). */
  areServersReal: false,
  areDesktopsReal: false,
  /** Why the servers could not be loaded. */
  problem: "",
  /** Everything went to another Modal account: the address of that Cubby. */
  movedTo: "",
  /** Everything came here from another account, so the icon on your phone still opens the old Cubby. */
  needsNewIcon: false,
  /** playit.gg is connected. */
  hasPlayit: false,
  /** The Minecraft servers, as GET /api/mc/servers gives them. We add two marks: `deleting`, while one is being
      deleted, and `newPlayit`, when playit.gg is just picked. */
  servers: [],
  /** Kind of server -> the version that "Latest" is now. */
  latest: {},
  /** What a CPU and memory cost, for costPerHour() in minecraft.js. */
  pricing: null,
  /** Server id -> who plays, and the lists of players. As GET /api/mc/servers/{id}/players gives them. */
  players: {},
  /** Server id -> {plugins, backups}, as GET /api/mc/servers/{id}/files gives them. */
  serverFiles: {},
  /** Server id -> [{name, start, end, went_wrong}], the newest first. */
  savedLogs: {},
  /** The desktops, as GET /api/desktops gives them. What they do now is in their `state`. */
  desktops: [],
  /** Windows and the Linux distros: [{id, name, sizes, looks}]. */
  systems: [],
  /** Why they could not be loaded. */
  desktopsProblem: "",
  /** Where the machines are, like "eu". null is anywhere. */
  region: null,
});

export const findServer = (id) => data.servers.find((server) => server.id === id);

/** Servers that have a page. */
export const isReady = (server) => !!server && !server.draft && !server.deleting;
