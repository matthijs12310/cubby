/** What the page calls the settings that need a restart. The keys come from changed_settings() in
    dashboard/server_status.py. */
const NAMES = {
  kind: "Kind",
  version: "Version",
  ram_mb: "Memory",
  cpu: "CPU",
  cpu_min: "CPU",
  mode: "Never interrupted",
  max_hours: "Longest run",
  idle_min: "Stop when empty",
  joins: "Other versions",
  plugins: "Plugins",
  join_to_start: "Join to start",
  address: "Join address",
  bedrock: "Bedrock players",
  motd: "Message",
  difficulty: "Difficulty",
  gamemode: "Game mode",
  "max-players": "Max players",
  "view-distance": "View distance",
  pvp: "PvP",
  "online-mode": "Mojang login check",
  hardcore: "Hardcore",
  "allow-flight": "Allow flight",
  password: "Password",
};
const MOST = 3;

/** Like "Memory, Difficulty and 2 more". */
export function restartNames(changed = []) {
  const names = [...new Set(changed.map((key) => NAMES[key] ?? "Other settings"))];
  const more = names.length - MOST;
  if (more > 0) return `${names.slice(0, MOST).join(", ")} and ${more} more`;
  return names.join(", ");
}
