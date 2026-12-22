/** Another kind of server for the same world, like from Paper to Fabric. */
import { ask } from "../../lib/bubble.svelte.js";
import { kindOf, minekubeProblem } from "../../lib/minecraft.js";
import { loadServers, sendChange } from "../../lib/servers.svelte.js";
import { saveSettings } from "../../lib/settings.svelte.js";

/** Asks first. `list` is the element for the question. */
export async function changeKind(server, to, list) {
  const from = kindOf(server);
  if (from === to) return;
  const text = whatChanges(server, from, to).join(" ");
  if (!(await ask(list, `Change to ${to.name}?`, text, "Change", "Cancel"))) return;
  await saveSettings();
  await sendChange(server.id, { kind: to.id });
  await loadServers(); // the newest version of that kind, and does it need a restart
}

function whatChanges(server, from, to) {
  return [
    "Your world gets a backup first.",
    from.adds === "mods" && "Blocks and items of mods disappear.",
    from.adds && from.adds !== to.adds && `Your ${from.adds} stay in Files, but do not work on ${to.name}.`,
    to.id === "folia" && from.adds === "plugins" && "Most plugins do not work on Folia.",
    server.address === "minekube" &&
      minekubeProblem(to.id) &&
      "The address changes too: Minekube does not work with it.",
  ].filter(Boolean);
}
