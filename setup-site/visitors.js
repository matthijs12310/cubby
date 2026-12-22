/** Who is asking? Only by IP address, and scrambled, so an own window or another browser changes nothing. */
import { createHmac } from "node:crypto";
import { Sandbox } from "@vercel/sandbox";

const MOST_AT_ONCE = 2;

/** An IPv6 user has a whole block of addresses, so only the part that stays the same counts. */
export function sameNetwork(ip) {
  if (!ip.includes(":") || ip.includes(".")) return ip;
  const [start, end] = ip.split("::");
  const first = start.split(":").filter(Boolean);
  const last = end?.split(":").filter(Boolean) ?? [];
  const zeros = end === undefined ? [] : Array(8 - first.length - last.length).fill("0");
  return [...first, ...zeros, ...last]
    .slice(0, 4)
    .map((group) => group.replace(/^0+(?=.)/, "").toLowerCase())
    .join(":");
}

/** VISITOR_SECRET is set in Vercel. Without it, someone could find the IP address again by trying all of them. */
export function visitorOf(request) {
  const ip = sameNetwork(request.headers.get("x-real-ip") || "");
  return createHmac("sha256", process.env.VISITOR_SECRET).update(ip).digest("hex").slice(0, 32);
}

export async function hasTooManyMachines(visitor) {
  let running = 0;
  for await (const machine of await Sandbox.list({ tags: { visitor } }))
    if (["pending", "running"].includes(machine.status)) running += 1;
  return running >= MOST_AT_ONCE;
}
