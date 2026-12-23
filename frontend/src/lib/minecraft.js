/** What there is to choose for a Minecraft or Terraria server: kinds, sizes and join addresses. */

/** `adds`: what the kind can have more of: "plugins", "mods" or "" for nothing.
    `fits`: how many players each of the SIZES can have, see below.
    `isAlone`: no other kind can use its worlds, and it can't use theirs. */
export const KINDS = [
  {
    id: "paper",
    name: "Paper",
    icon: "star",
    about: "Plugins, good for most servers",
    adds: "plugins",
    fits: [10, 15, 30, 30],
  },
  {
    id: "purpur",
    name: "Purpur",
    icon: "gear",
    about: "Paper with more settings",
    adds: "plugins",
    fits: [10, 15, 30, 30],
  },
  {
    id: "folia",
    name: "Folia",
    icon: "users",
    about: "For very many players, few plugins",
    experimental: "Experimental. Most plugins do not work on it.",
    adds: "plugins",
    fits: [10, 15, 30, 30],
  },
  { id: "fabric", name: "Fabric", icon: "plug", about: "Mods", adds: "mods", fits: [5, 6, 8, 8] },
  {
    id: "neoforge",
    name: "NeoForge",
    icon: "hammer",
    about: "Mods, also the big ones",
    adds: "mods",
    fits: [2, 3, 6, 6],
  },
  { id: "vanilla", name: "Vanilla", icon: "cube", about: "Plain Minecraft", adds: "", fits: [5, 6, 8, 8] },
  {
    id: "pumpkin",
    name: "Pumpkin",
    icon: "pumpkin",
    about: "Starts at once, but not complete",
    experimental: "Experimental. Pistons and dispensers do not work yet, and there are no Paper plugins.",
    adds: "",
    fits: [4, 5, 6, 6], // measured with 0.3.0 on Minecraft 26.4
    isAlone: true,
  },
  {
    id: "bedrock",
    name: "Bedrock",
    icon: "phone",
    about: "Only for phones, consoles and Windows",
    adds: "",
    isAlone: true,
  },
  {
    id: "terraria",
    name: "Terraria",
    icon: "tree",
    about: "The normal game",
    adds: "",
    isAlone: true,
    isTerraria: true,
  },
  {
    id: "tmodloader",
    name: "tModLoader",
    icon: "plug",
    about: "Mods, like Calamity",
    adds: "mods",
    isAlone: true,
    isTerraria: true,
    needsMemory: true,
  },
  {
    id: "tshock",
    name: "TShock",
    icon: "shield",
    about: "Plugins, but often late with game updates",
    adds: "",
    isAlone: true,
    isTerraria: true,
  },
];
export const kindOf = (server) => KINDS.find((kind) => kind.id === server?.kind) || KINDS[0];
export const isTerraria = (server) => !!kindOf(server).isTerraria;
/** Microsoft's own server. It has only the newest version, and players can only join through playit.gg. */
export const isBedrock = (server) => server?.kind === "bedrock";
/** tModLoader has its mods on Steam, and gets the newest ones by itself at each start. */
export const hasSteamMods = (server) => server?.kind === "tmodloader";
export const modPage = (server, { slug }) =>
  hasSteamMods(server)
    ? `https://steamcommunity.com/sharedfiles/filedetails/?id=${slug}`
    : `https://modrinth.com/project/${slug}`;
/** Opens Terraria through Steam, and it joins by itself. The same as in web/wake.html. */
export function steamLink(server, address) {
  const [host, port = "7777"] = address.split(":");
  const app = server.kind === "tmodloader" ? 1281930 : 105600;
  return `steam://run/${app}//${encodeURIComponent(`-join ${host} -port ${port}`)}`;
}
export const gameOf = (server) => (isTerraria(server) ? "Terraria" : "Minecraft");

/** `cpu_min` is always paid while the server is on, and it can use up to `cpu`.
    How many players fit is in `fits` of the kind. Measured on Modal with Minecraft 1.21.11 and test players in groups of
    three: two at a base with animals, villagers and hoppers, one running into new land. It fits when a tick takes about
    half of its 50 ms, so there is room for farms and plugins. One thread runs the world: a bigger machine than Large
    has more memory (for mods), but does not take more players. */
const SIZES = [
  { id: "small", name: "Small", ram_mb: 2048, cpu_min: 0.5, cpu: 2 },
  { id: "normal", name: "Normal", ram_mb: 3072, cpu_min: 0.5, cpu: 2 },
  { id: "large", name: "Large", ram_mb: 6144, cpu_min: 1, cpu: 4 },
  { id: "huge", name: "Huge", ram_mb: 12288, cpu_min: 2, cpu: 8 }, // you choose how big
];
const LIGHT_SIZES = [
  { id: "small", name: "Small", players: 4, ram_mb: 1024, cpu_min: 0.25, cpu: 1 },
  { id: "normal", name: "Normal", players: 8, ram_mb: 2048, cpu_min: 0.5, cpu: 2 },
  { id: "large", name: "Large", players: 20, ram_mb: 4096, cpu_min: 1, cpu: 4 },
];
/** Mods need much more memory: Calamity alone takes 1.5 GB. */
const MODDED_TERRARIA_SIZES = [
  { id: "small", name: "Small", players: 4, ram_mb: 2048, cpu_min: 0.5, cpu: 2 },
  { id: "normal", name: "Normal", players: 8, ram_mb: 4096, cpu_min: 0.5, cpu: 2 },
  { id: "large", name: "Large", players: 20, ram_mb: 6144, cpu_min: 1, cpu: 4 },
];
export function sizesOf(server) {
  if (isBedrock(server)) return LIGHT_SIZES;
  if (!isTerraria(server)) {
    return SIZES.map((size, i) => ({ ...size, players: kindOf(server).fits[i] }));
  }
  return kindOf(server).needsMemory ? MODDED_TERRARIA_SIZES : LIGHT_SIZES;
}

/** For a new Terraria world. */
export const WORLD_SIZES = [
  { id: "small", name: "Small", about: "1-3 players" },
  { id: "medium", name: "Medium", about: "Good for most groups" },
  { id: "large", name: "Large", about: "Takes longer to make" },
];
export const WORLD_MODES = [
  { id: "classic", name: "Classic", icon: "star" },
  { id: "expert", name: "Expert", icon: "flask" },
  { id: "master", name: "Master", icon: "skull" },
  { id: "journey", name: "Journey", icon: "paint", about: "Only for Journey characters" },
];

export const customSize = (memoryGB, cpu) => ({
  ram_mb: memoryGB * 1024,
  cpu,
  cpu_min: Math.max(1, cpu / 4),
});

/** The cost per hour of a size, {low, high}. `mode` is "flex" or "steady". `pricing` comes from the server. */
export function costPerHour(size, mode, pricing) {
  if (!pricing) return null;
  const rate = pricing[mode] || pricing.flex;
  const memory = ((size.ram_mb + pricing.overhead_mb) / 1024) * rate.gib;
  return { low: size.cpu_min * rate.cpu + memory, high: size.cpu * rate.cpu + memory };
}

/** How friends can join. `example` is an address in two parts, the first one is shown bigger. */
export const ADDRESSES = [
  {
    id: "playit",
    name: "playit.gg",
    icon: "star",
    title: "Fast, needs an account",
    example: ["edu-shipping", ".tun.ply.gg"],
    good: ["Same address", "Fastest"],
    bad: ["Make a free account"],
  },
  {
    id: "minekube",
    name: "Minekube",
    icon: "link",
    title: "No account",
    example: ["my-server", ".play.minekube.net"],
    good: ["Same address", "Nothing to do"],
    bad: ["Ad in the player list", "Whitelist needed"],
  },
  {
    id: "modal",
    name: "Modal",
    icon: "cloud",
    title: "Just try it",
    example: ["r491", ".modal.host:33365"],
    good: ["Nothing to do"],
    bad: ["New address each start", "Slower"],
  },
];
/** Where friends join now. `address` is "" while nobody can join. `isInstead`: the address you picked does not work, so it
    is the one of Modal. */
export function joinNow(server) {
  const { status, join } = server.state;
  if (status !== "running" || !join) return { address: "", isInstead: false };
  const own = join[server.address || "modal"];
  if (own || isBedrock(server)) return { address: own || "", isInstead: false }; // Bedrock can't join over Modal
  return { address: join.modal || "", isInstead: !!join.modal };
}
export const MINEKUBE_ENDING = ".play.minekube.net";
/** The same as in dashboard/server_settings.py. */
export const cleanMinekubeName = (text) =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+/, "")
    .slice(0, 16)
    .replace(/-+$/, "");
export const minekubeNameProblem = (name) => (name.length < 4 ? "At least 4 letters or numbers" : "");

/** Kind -> the first version that Minekube works on. The same as in servers/software.py. */
const MINEKUBE_FROM = { paper: "1.17", purpur: "1.17", folia: "1.19.4", fabric: "1.19.4", pumpkin: "26.4" };

/** Java servers that can let Bedrock players in through playit.gg. The same as in servers/software.py. */
const GEYSER_KINDS = ["paper", "purpur", "folia"];
export const canAddBedrock = ({ kind = "paper", version = "latest" }) =>
  GEYSER_KINDS.includes(kind) && (version === "latest" || !isOlder(version, [1, 20, 5]));
/** What Bedrock players type. "" when they can't join. */
export const bedrockAddress = (server) =>
  server?.bedrock && server.address === "playit" ? (server.playit_bedrock_address || "").split(":")[0] : "";

/** The same, but only while the server is on and they can really join. */
export const bedrockNow = (server) =>
  !isBedrock(server) && joinNow(server).address ? (server.state.join.bedrock ?? "") : "";

/** Why this server can not use Minekube, or "". */
export function minekubeProblem(kind, version = "latest") {
  const from = MINEKUBE_FROM[kind];
  if (!from) return "Not for this kind of server";
  if (version !== "latest" && isOlder(version, from.split(".").map(Number))) return `Needs ${from} or newer`;
  return "";
}

/** `than` is a list of numbers, like [1, 20, 5]. */
export function isOlder(version, than) {
  const numbers = version.split(".").map(Number);
  for (let i = 0; i < Math.max(numbers.length, than.length); i++) {
    const difference = (numbers[i] || 0) - (than[i] || 0);
    if (difference) return difference < 0;
  }
  return false;
}
