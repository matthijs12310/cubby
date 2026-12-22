/** Gives every visitor an own small machine (a Vercel Sandbox) that runs setup.py, and takes it away again.
    The page talks to that machine itself, so the Modal login and the passphrase never come here. */
import { randomBytes } from "node:crypto";
import { setTimeout as wait } from "node:timers/promises";
import { Sandbox } from "@vercel/sandbox";
import { isOwner } from "../owner.js";
import { hasTooManyMachines, visitorOf } from "../visitors.js";

const REPO = "https://github.com/matthijs12310/cubby.git";
const PORT = 8000;
/** The machine always ends after this, also when the visitor just leaves. */
const LONGEST_MS = 20 * 60 * 1000;

const answer = (data, status = 200) =>
  Response.json(data, { status, headers: { "Cache-Control": "no-store" } });

/** Only our own page may ask, not another website. */
const isOurPage = (request) =>
  request.headers.get("origin") === new URL(request.url).origin && request.headers.get("x-cubby") === "1";

export async function POST(request) {
  if (!isOurPage(request)) return answer({ error: "Not allowed" }, 403);
  const id = `setup-${randomBytes(16).toString("hex")}`;
  const key = randomBytes(32).toString("hex");
  let machine;
  try {
    const visitor = visitorOf(request);
    if (!isOwner(request) && (await hasTooManyMachines(visitor)))
      return answer({ error: "You already have two setups open. Finish one, or wait 20 minutes." }, 429);
    machine = await Sandbox.create({
      name: id,
      image: "vercel/sandbox/python:3.14",
      source: { type: "git", url: REPO, depth: 1 },
      resources: { vcpus: 1 },
      region: "fra1",
      ports: [PORT],
      timeout: LONGEST_MS,
      tags: { visitor },
      persistent: false, // nothing is kept when it ends
    });
    await machine.runCommand({
      cmd: "uv",
      args: ["run", "--no-project", "--with", "modal", "python", "setup.py"],
      cwd: "/vercel/cubby", // the repo is placed there
      env: {
        CUBBY_SETUP_PORT: String(PORT),
        CUBBY_SETUP_KEY: key,
        CUBBY_SETUP_SITE: new URL(request.url).origin,
      },
      detached: true,
    });
    return answer({ id, key, url: machine.domain(PORT) });
  } catch (error) {
    console.error("No machine:", error.message);
    await machine?.stop().catch(() => {});
    return answer({ error: "All places are taken. Try again in a few minutes." }, 503);
  }
}

/** The id is random and only the visitor has it, so nobody can stop the machine of someone else. */
export async function DELETE(request) {
  if (!isOurPage(request)) return answer({ error: "Not allowed" }, 403);
  const id = new URL(request.url).searchParams.get("id") || "";
  if (!/^setup-[0-9a-f]{32}$/.test(id)) return answer({ error: "Not found" }, 404);
  try {
    const machine = await Sandbox.get({ name: id });
    await wait(5000); // a theme that was picked just now is still being saved
    await machine.stop();
  } catch (error) {
    console.error("Not stopped:", error.message); // it ends by itself later
  }
  return answer({ ok: true });
}
