/** The parts of the settings. `words`: what people type in the search to find it. */
export const SETTINGS_PARTS = [
  {
    id: "general",
    name: "General",
    icon: "cube",
    words: "name icon kind version newer older viaversion viabackwards idle stop when empty longest run",
  },
  { id: "size", name: "Size", icon: "size", words: "memory cpu ram interrupted cost" },
  {
    id: "game",
    name: "Game",
    icon: "pad",
    words: "difficulty mode players pvp whitelist seed password motd",
  },
  {
    id: "address",
    name: "Join address",
    icon: "link",
    words: "playit minekube modal bedrock phone console geyser",
  },
  { id: "friends", name: "Friends can start it", icon: "play", words: "link join to start railway" },
  { id: "delete", name: "Delete", icon: "x", isRed: true, words: "remove reset world" },
];
