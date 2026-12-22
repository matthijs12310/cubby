/** What the page shows. Every part that uses something in here changes by itself when it changes. */
export const data = $state({
  loaded: false,
  /** Why the servers could not be loaded. */
  problem: "",
  /** The Minecraft servers, as GET /api/mc/servers gives them. With `deleting: true` while one is being deleted. */
  servers: [],
  /** Kind of server -> the version that "Latest" is now. */
  latest: {},
  /** What a CPU and memory cost, for costPerHour() in minecraft.js. */
  pricing: null,
  /** The Windows VPS, as GET /api/win/status gives it. */
  windows: null,
  /** The size that is picked for the next start of Windows. */
  windowsSize: "s",
  /** Stop is pressed, or Windows is saving. */
  windowsStopping: false,
});
