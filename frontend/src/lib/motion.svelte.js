/** How things move. For `in:`, `out:`, `transition:` and `animate:` in the components. */
import { cubicIn, linear } from "svelte/easing";

/** `still`: nothing moves now. */
export const motion = { still: false };

const lessMotion = matchMedia("(prefers-reduced-motion: reduce)");
const time = (ms) => (motion.still || lessMotion.matches ? 0 : ms);

/** The same curve as --ease in web/style.css, cubic-bezier(.2, .8, .2, 1): fast first, then slow. */
function ease(x) {
  const curve = (t, a, b) => 3 * (1 - t) ** 2 * t * a + 3 * (1 - t) * t ** 2 * b + t ** 3;
  let low = 0;
  let high = 1;
  for (let i = 0; i < 20; i++) {
    const middle = (low + high) / 2;
    if (curve(middle, 0.2, 0.2) < x) low = middle;
    else high = middle;
  }
  return curve((low + high) / 2, 0.8, 1);
}

/** Other words fade in. */
export const fadeIn = () => ({ duration: time(350), easing: linear, css: (t) => `opacity:${t}` });

/** A card comes in. */
export const growIn = () => ({
  duration: time(380),
  easing: ease,
  css: (t) => `opacity:${t};transform:scale(${0.85 + 0.15 * t})`,
});

/** Opens or closes sideways, together with the space next to it. */
export function openSideways(node) {
  const width = node.offsetWidth;
  const gap = parseFloat(getComputedStyle(node.parentElement).columnGap) || 0;
  return {
    duration: time(300),
    easing: ease,
    css: (t) => `width:${width * t}px;margin-left:${-gap * (1 - t)}px;opacity:${t};overflow:hidden`,
  };
}

/** For the cards in a list: they move to their new place (`animate:`), and fade away at their old one (`out:`).
    Call `remember` just before the list changes.
    It uses the place inside the list, so a list that moves itself does not move its cards twice. */
export function placesIn(getList) {
  const places = new WeakMap();
  const placeOf = (node) => ({ x: node.offsetLeft, y: node.offsetTop });
  return {
    remember() {
      for (const node of getList()?.children ?? []) places.set(node, placeOf(node));
    },
    move(node) {
      const now = placeOf(node);
      const old = places.get(node) ?? now;
      const x = old.x - now.x;
      const y = old.y - now.y;
      return {
        duration: x || y ? time(380) : 0,
        easing: ease,
        css: (t, u) => `transform:translate(${x * u}px,${y * u}px)`,
      };
    },
    /** Svelte takes the card out of the list at once (position: absolute), so it needs its old place. */
    leave(node) {
      const { x, y } = places.get(node) ?? placeOf(node);
      return {
        duration: time(220),
        easing: (t) => 1 - cubicIn(1 - t),
        css: (t) => `left:${x}px;top:${y}px;opacity:${t};transform:scale(${0.85 + 0.15 * t})`,
      };
    },
  };
}
