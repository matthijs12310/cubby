import { ask } from "../lib/bubble.svelte.js";

/** Gives true or false. */
export function askRestart(server, button) {
  const isPlaying = server.state.players?.length > 0;
  const text = isPlaying ? "The players must join again." : "Nobody is playing now.";
  return ask(button, `Restart ${server.name}?`, text, "Restart now", "Cancel");
}
