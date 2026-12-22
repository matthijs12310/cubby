/** From one server to another most of the page is the same. So each part turns into the same part of the other server:
    what is equal stands still, other words fade, and a part with another size or place moves there. */
import { flushSync } from "svelte";
import { lessMotion, motion } from "../lib/motion.svelte.js";

const PARTS = "[data-part], .console, .card, .add-player, .files";
const root = document.documentElement;
/** Here the list of servers is next to the page. */
const isWide = matchMedia("(min-width:761px)");

let latest = null;

export function switchServer(change) {
  if (!isWide.matches || lessMotion.matches || !document.startViewTransition) return change();

  nameParts(true);
  root.classList.add("swap");
  const run = (latest = document.startViewTransition(() => {
    motion.still = motion.isSwitching = true;
    try {
      flushSync(change);
    } finally {
      motion.still = motion.isSwitching = false;
    }
    nameParts(true);
  }));
  run.ready.catch(() => {}); // the next one came before this one was done
  run.finished.finally(() => {
    if (run !== latest) return;
    nameParts(false);
    root.classList.remove("swap");
  });
}

/** Parts with the same name turn into each other. */
function nameParts(isOn) {
  const parts = document.querySelectorAll(`.view:not([hidden]) :is(${PARTS})`);
  let number = 0;
  for (const part of parts) {
    const name = part.dataset.part ?? `part-${(number += 1)}`;
    part.style.viewTransitionName = isOn && part.offsetWidth ? `swap-${name}` : "";
    part.style.viewTransitionClass = isOn && part.matches(".card, .console") ? "box" : "";
  }
}
