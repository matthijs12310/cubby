/** The short link: getcubby.vercel.app/<name> goes to the Cubby of that Modal workspace, and
    getcubby.vercel.app/<name>/<server> to the friends page of one server.
    Nothing is saved: the long address is always made of the name and one of four regions. */
const REGIONS = ["eu-west", "us-east", "us-west", "ap-south"];
/** A Cubby that sleeps answers slowly. Modal itself says very quickly that there is nothing in the other regions. */
const LAST_CHANCE_MS = 800;

const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/** Gives the address of this Cubby, or "". */
export async function findCubby(name) {
  const asks = REGIONS.map((region) => {
    const url = `https://${name}--cubby.${region}.modal.run`;
    const ask = { url, answer: "" };
    ask.done = fetch(`${url}/healthz`, { redirect: "manual", signal: AbortSignal.timeout(20000) })
      .then(({ status }) => (ask.answer = status === 404 ? "no" : "yes"))
      .catch(() => (ask.answer = "no"));
    return ask;
  });
  const found = () => asks.find((ask) => ask.answer === "yes");
  const open = () => asks.filter((ask) => !ask.answer);

  while (!found() && open().length > 1) await Promise.race(open().map((ask) => ask.done));
  if (!found() && open().length) await Promise.race([open()[0].done, wait(LAST_CHANCE_MS)]);
  return (found() || open()[0])?.url || "";
}

export async function GET(request) {
  const { searchParams } = new URL(request.url);
  const name = (searchParams.get("name") || "").toLowerCase();
  const code = searchParams.get("code") || "";
  const page = /^[a-zA-Z0-9_-]{1,40}$/.test(code) ? `/join/${code}` : "";
  const url = /^[a-z0-9][a-z0-9-]{0,50}$/.test(name) && (await findCubby(name));
  if (url)
    return new Response(null, { status: 302, headers: { Location: url + page, "Cache-Control": "no-store" } });
  return new Response(null, {
    status: 302,
    headers: { Location: "/?nothing-here", "Cache-Control": "no-store" },
  });
}
