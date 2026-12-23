/** On a wide screen the page gets narrower next to the help panel. Making it narrower bit by bit lets the cards jump
    between the rows. So it changes once, and the browser moves every part from its old place to the new one. */
import { lessMotion } from "../lib/motion.svelte.js";

const PARTS = ".card,.console,.screen,.add-server,.tabs,.head>*,.kinds h2,.restart,.stats>.help-button";
const root = document.documentElement;
const isWide = matchMedia("(min-width:1101px)");

let latest = null;

export function makeRoom(change) {
  if (!document.startViewTransition || lessMotion.matches || !isWide.matches) return change();

  const panel = document.querySelector("#help");
  const parts = [...document.querySelectorAll(PARTS)].filter(isNearScreen).slice(0, 40);
  const nameParts = (isOn) => {
    panel.style.viewTransitionName = isOn ? "help" : "";
    parts.forEach((part, index) => {
      part.style.viewTransitionName = isOn ? `part-${index}` : "";
      part.style.viewTransitionClass = isOn ? classOf(part) : "";
    });
  };

  nameParts(true);
  root.classList.add("helpgo");
  const run = (latest = document.startViewTransition(() => {
    root.classList.add("still");
    change();
    void panel.offsetWidth;
    root.classList.remove("still");
  }));
  run.ready.catch(() => {}); // pressed again before it was done
  run.finished.finally(() => {
    if (run !== latest) return;
    nameParts(false);
    root.classList.remove("helpgo");
  });
}

function isNearScreen(element) {
  const { width, top, bottom } = element.getBoundingClientRect();
  return width > 0 && top < innerHeight * 1.5 && bottom > -200;
}

/** Parts with a border, see .helpgo in web/style.css. */
function classOf(part) {
  if (part.matches(".card")) return "box";
  return part.matches(".console,.screen") ? "box deep" : "";
}
