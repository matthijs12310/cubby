/** The servers for the menu and Home. While the window for a new server is open they stay as they are, so you see the
    new one come in when the window closes. */
import { wizard } from "../wizard/wizard.svelte.js";
import { data } from "./data.svelte.js";

let kept = null;

export function listedServers() {
  if (!wizard.isVisible || !kept) kept = data.servers;
  return kept;
}
