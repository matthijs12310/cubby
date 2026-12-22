/** What the page shows. Every part that uses something in here changes by itself when it changes. */
export const data = $state({
  /** There is a list of servers to show. */
  loaded: false,
  /** The servers and Windows come from Modal now, and not from what this tab remembered (remember.js). */
  areServersReal: false,
  isWindowsReal: false,
  /** Why the servers could not be loaded. */
  problem: "",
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
  /** The Windows VPS, as GET /api/win/status gives it. */
  windows: null,
  /** Why its status could not be loaded. */
  windowsProblem: "",
  /** The size that is picked for the next start of Windows. */
  windowsSize: "s",
  /** Stop is pressed, or Windows is saving. */
  windowsStopping: false,
});

export const findServer = (id) => data.servers.find((server) => server.id === id);

/** Servers that have a page. */
export const isReady = (server) => !!server && !server.draft && !server.deleting;
