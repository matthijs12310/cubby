/** The plugins and mods that Cubby adds by itself. The ids are how they call themselves, see servers/extras.py. */
const ABOUT = {
  "geyser-spigot": ["Geyser", "Lets Bedrock players in", "https://geysermc.org"],
  floodgate: ["Floodgate", "Bedrock players need no Java account", "https://geysermc.org/wiki/floodgate"],
  viaversion: ["ViaVersion", "Lets newer versions join", "https://modrinth.com/project/viaversion"],
  viabackwards: ["ViaBackwards", "Lets older versions join", "https://modrinth.com/project/viabackwards"],
  viarewind: ["ViaRewind", "Lets very old versions join", "https://modrinth.com/project/viarewind"],
  viafabric: ["ViaFabric", "ViaVersion needs it on Fabric", "https://modrinth.com/project/viafabric"],
  "fabric-api": ["Fabric API", "The other mods need it", "https://modrinth.com/project/fabric-api"],
  "fabricproxy-lite": [
    "FabricProxy-Lite",
    "For the Minekube address",
    "https://modrinth.com/project/fabricproxy-lite",
  ],
  connect: ["Minekube Connect", "For the Minekube address", "https://connect.minekube.com"],
  cubby: ["Cubby", "Whitelist news, no chat warning", ""],
};

/** [{id, name, about, link, version}] of this server: of now when it is on, else of the last start. */
export function extrasOf(server, files) {
  const isOff = server.state.status === "stopped";
  const extras = (!isOff && server.state.extras) || files?.extras || [];
  return extras.map(({ id, version }) => {
    const [name, about, link] = ABOUT[id] ?? [id, "", ""];
    return { id, name, about, link, version: version.match(/^[\d.]*\d/)?.[0] ?? version };
  });
}
