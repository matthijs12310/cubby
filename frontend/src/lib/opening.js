/** The first time (after the login, or with nothing to show) the cube turns until all is there. Then it becomes the
    logo, and the page comes in. */
import { lessMotion, openOneByOne } from "./motion.svelte.js";

const EASE = "cubic-bezier(.2,.8,.2,1)";
const root = document.documentElement;
const cube = document.querySelector("#openingCube");
/** The login page left the cube at this place. Else it is in the middle. */
const cubePlace = cube.style.transform || "none";

const waitingFor = [];
/** The opening waits for this too. For a part of the page that loads something itself. */
export const openAfter = (promise) => waitingFor.push(promise);
export const partsAreReady = () => Promise.all(waitingFor);

export const isOpening = () => root.classList.contains("look");

export function startOpening() {
  if (!isOpening()) return cube.remove();
  if (cubePlace === "none" && !lessMotion.matches)
    cube.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 250, easing: EASE });
  setTimeout(showPage, 9000); // something does not answer: show what there is
}

export function showPage() {
  if (!isOpening()) return;
  root.classList.remove("look");
  if (lessMotion.matches) return cube.remove();
  openOneByOne(document.querySelector(".view:not([hidden])"));
  menuComesIn();
  cubeBecomesLogo();
}

const isInSight = (element) => element.getBoundingClientRect().width > 0;

function menuComesIn() {
  const parts = [...document.querySelectorAll("[data-comes-in]")].filter(isInSight);
  parts.forEach((part, index) =>
    part.animate(
      [
        { opacity: 0, transform: "translateX(-16px)" },
        { opacity: 1, transform: "none" },
      ],
      {
        duration: 360,
        delay: 90 + index * 25,
        easing: EASE,
        fill: "backwards",
      },
    ),
  );
}

function cubeBecomesLogo() {
  const logo = [...document.querySelectorAll(".brand svg, .phone-top svg")].find(isInSight);
  cube.setAttribute("still", "");
  cube.style.display = "block";
  cube.style.transform = "";
  if (logo) logo.style.visibility = "hidden";
  const frames = logo
    ? [{ transform: cubePlace }, { transform: moveTo(logo) }]
    : [
        { opacity: 1, transform: cubePlace },
        { opacity: 0, transform: "scale(1.5)" },
      ];
  cube
    .animate(frames, { duration: logo ? 560 : 300, easing: EASE, fill: "forwards" })
    .finished.finally(() => {
      if (logo) logo.style.visibility = "";
      cube.remove();
    });
}

/** From the place of the big cube to the place of another element. */
function moveTo(element) {
  const from = cube.getBoundingClientRect();
  const to = element.getBoundingClientRect();
  const x = to.left + to.width / 2 - from.left - from.width / 2;
  const y = to.top + to.height / 2 - from.top - from.height / 2;
  return `translate(${x}px, ${y}px) scale(${to.height / from.height})`;
}
