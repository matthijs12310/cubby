/** The icon, the name and the buttons fly between the middle of the page (off) and the top (on). */
import { lessMotion, motion } from "../lib/motion.svelte.js";

const PARTS = ["[data-part=icon]", "h1", ".status", "[data-part=act]", "[data-part=join]"];
const EASE = "cubic-bezier(.3, .9, .2, 1)";
const FLIGHT_MS = 750;

const visible = (element) => element?.getBoundingClientRect().width > 0;

function placesIn(root) {
  const places = new Map();
  for (const part of PARTS) {
    const element = root?.querySelector(part);
    if (!visible(element)) continue;
    const { left, top, height } = element.getBoundingClientRect();
    const isText = ["h1", ".status"].includes(part);
    places.set(part, { left, top, size: isText ? parseFloat(getComputedStyle(element).fontSize) : height });
  }
  return places;
}

/** `watch()` gives true while the parts are in the middle. */
export function flyOnChange(getPage, watch) {
  let before;
  let was = watch();
  $effect.pre(() => {
    if (watch() !== was) before = placesIn(getPage());
  });
  $effect(() => {
    const isInMiddle = watch();
    if (isInMiddle === was) return;
    was = isInMiddle;
    const old = before;
    if (motion.still || motion.isSwitching || lessMotion.matches) return;
    queueMicrotask(() => fly(getPage(), old, isInMiddle)); // after smoothSize, which has nothing to do now
  });
}

function fly(page, old, isInMiddle) {
  if (!page) return;
  for (const part of page.querySelectorAll(PARTS.join() + ",[data-part=who]"))
    for (const animation of part.getAnimations())
      if (!(animation instanceof CSSAnimation)) animation.cancel();

  // What comes from below must not make the page longer.
  page.style.overflow = "clip";
  page.style.overflowClipMargin = "24px";
  setTimeout(() => (page.style.overflow = page.style.overflowClipMargin = ""), FLIGHT_MS + 250);

  let number = 0;
  for (const [part, now] of placesIn(page)) {
    const from = old.get(part);
    const start = from
      ? {
          transform: `translate(${from.left - now.left}px, ${from.top - now.top}px) scale(${from.size / now.size})`,
        }
      : { opacity: 0, transform: "scale(.7)" };
    page.querySelector(part).animate(
      [
        { transformOrigin: from ? "0 0" : "50% 50%", ...start },
        { transformOrigin: from ? "0 0" : "50% 50%", transform: "none" },
      ],
      {
        duration: FLIGHT_MS,
        delay: (number += 1) * 30,
        easing: EASE,
        fill: "backwards",
      },
    );
  }

  // The tabs are in the way of the name: they come back when it is there.
  const tabs = page.querySelector("[data-part=tabs]");
  const comeIn = (element, from, delay, duration = 420) =>
    element?.animate(
      [
        { opacity: 0, transform: `translateY(${from}px)` },
        { opacity: 1, transform: "none" },
      ],
      { duration, delay, easing: "cubic-bezier(.2, .8, .2, 1)", fill: "backwards" },
    );
  if (visible(tabs)) comeIn(tabs, -8, 330);
  if (isInMiddle) return comeIn(page.querySelector(".last-log"), 16, 260);
  const body = page.querySelector("[data-tab-body]");
  [...(body?.children ?? [])].forEach((card, index) => comeIn(card, 160, 120 + index * 60, 650));
}
