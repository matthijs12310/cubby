/** The owner of this website can test without the limits. Opening /api/owner?key=... once puts a cookie in that browser.
    The key is OWNER_KEY in Vercel. The firewall rule there also looks at this cookie. */
import { createHash, timingSafeEqual } from "node:crypto";

export const COOKIE = "cubby_owner";

const scramble = (text) => createHash("sha256").update(text).digest();

export function isOwnerKey(key) {
  const right = process.env.OWNER_KEY;
  return !!right && !!key && timingSafeEqual(scramble(key), scramble(right));
}

export function isOwner(request) {
  const cookies = (request.headers.get("cookie") || "").split("; ");
  return isOwnerKey(cookies.find((cookie) => cookie.startsWith(`${COOKIE}=`))?.slice(COOKIE.length + 1));
}
