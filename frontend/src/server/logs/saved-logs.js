/** Reads a saved log. A log that is complete never changes, so it is read once. */
import { api } from "../../lib/api.js";

const known = new Map();

export async function readLog(serverId, { name, end }) {
  const key = `${serverId}/${name}/${end}`;
  if (known.has(key)) return known.get(key);
  const { text } = await api("GET", `/api/mc/servers/${serverId}/logs/${name}`);
  known.set(key, text.trimEnd());
  if (known.size > 10) known.delete(known.keys().next().value);
  return known.get(key);
}
