/** Asks for new lines again and again. The server waits with its answer until there is one, so you see it at once. */
import { api, wait } from "../../lib/api.js";
import { logs } from "../../lib/servers.svelte.js";

/** `view` is a LogView. Gives {stop, isStarted}: a function, and a promise for the first answer. */
export function followLog(id, view) {
  const stop = new AbortController();
  const { signal } = stop;
  let started;
  const isStarted = new Promise((done) => (started = done));

  const askFrom = (line, mayWait) =>
    api(
      "GET",
      `/api/mc/servers/${id}/log?since=${line}${mayWait ? "&wait=1" : ""}`,
      undefined,
      undefined,
      signal,
    );

  async function readNew() {
    /** `next`: the number of the last line we have. `boot`: the start of the server that it belongs to. */
    const known = (logs[id] ??= { text: "", next: 0, boot: null });
    let answer = await askFrom(known.next, true);
    if (known.boot && answer.boot !== known.boot) {
      // The server started again: its log starts at 1. Read it from the beginning.
      view.addNow("\n--- server started again ---\n");
      if (known.next) answer = await askFrom(0, false);
    }
    if (signal.aborted) return;
    if (answer.lines?.length) {
      const text = answer.lines.map(([, line]) => line).join("\n") + "\n";
      if (known.next) view.add(text);
      else view.addFirst(text);
    }
    known.boot = answer.boot;
    known.next = answer.seq;
    return answer.live;
  }

  (async () => {
    while (!signal.aborted) {
      const canWait = await readNew().catch(() => false); // not answering yet
      started();
      await wait(canWait ? 30 : 2000);
    }
  })();
  return { stop: () => stop.abort(), isStarted };
}
