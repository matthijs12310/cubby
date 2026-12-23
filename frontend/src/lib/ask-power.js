/** The questions before Stop and Restart. All give true or false. */
import { ask } from "./bubble.svelte.js";

export function askRestart(server, button) {
  const text = countPlayers(server) ? "The players must join again." : "Nobody is playing now.";
  return ask(button, `Restart ${server.name}?`, text, "Restart now", "Cancel");
}

export function askStop(server, button) {
  const count = countPlayers(server);
  const text = count
    ? `${count} ${count === 1 ? "player is" : "players are"} still playing. The world is saved.`
    : "Nobody is playing now. The world is saved.";
  return ask(button, `Stop ${server.name}?`, text, "Stop", "Cancel");
}

export function askStopDesktop(desktop, button) {
  let text = "Open programs close, and your files are saved.";
  if (desktop.keep_apps) text = "Your files and open programs are saved.";
  else if (desktop.keep_files === false) text = "Everything on it goes away.";
  return ask(button, `Stop ${desktop.name}?`, text, "Stop", "Cancel");
}

const countPlayers = (server) => server.state.players?.length ?? 0;
