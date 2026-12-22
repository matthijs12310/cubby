/** Your own short address for Cubby. Everything goes on to your dashboard on Modal, and nothing is saved here. */
export default {
  fetch(request, { CUBBY }) {
    const here = new URL(request.url);
    const cubby = addressOf(CUBBY);
    if (!cubby || cubby.host === here.host)
      return new Response("Set CUBBY to the address of your dashboard on Modal, in the settings of this Worker.", { status: 500 });

    const headers = new Headers(request.headers);
    // The dashboard only shows a desktop to its own page. This page is that page, with another name.
    if (headers.get("origin") === here.origin) headers.set("origin", cubby.origin);
    // Who types a wrong passphrase too often has to wait. That should be one visitor, not all of them.
    const visitor = headers.get("cf-connecting-ip");
    if (visitor) headers.set("x-forwarded-for", visitor);
    return fetch(new URL(here.pathname + here.search, cubby), new Request(request, { headers, redirect: "manual" }));
  },
};

/** It is also good without "https://". */
function addressOf(text = "") {
  try {
    return new URL(text.includes("://") ? text.trim() : `https://${text.trim()}`);
  } catch {
    return null;
  }
}
