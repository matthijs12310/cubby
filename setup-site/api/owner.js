import { COOKIE, isOwnerKey } from "../owner.js";

const YEAR_SECONDS = 365 * 24 * 3600;

export function GET(request) {
  const key = new URL(request.url).searchParams.get("key");
  const headers = new Headers({ Location: "/", "Cache-Control": "no-store" });
  if (isOwnerKey(key))
    headers.set(
      "Set-Cookie",
      `${COOKIE}=${key}; Path=/; Max-Age=${YEAR_SECONDS}; HttpOnly; Secure; SameSite=Lax`,
    );
  return new Response(null, { status: 302, headers });
}
