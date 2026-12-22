/** How things move. For `in:`, `out:`, `transition:` and `animate:` in the components. */
import { cubicIn, linear } from "svelte/easing";

/** `still`: nothing moves now. */
export const motion = { still: false };

export const lessMotion = matchMedia("(prefers-reduced-motion: reduce)");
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

/** For what goes away: slow first, then fast. */
const easeAway = (t) => 1 - cubicIn(1 - t);

/** Other words fade in. */
export const fadeIn = () => ({ duration: time(350), easing: linear, css: (t) => `opacity:${t}` });

/** A card comes in. */
export const growIn = () => ({
  duration: time(380),
  easing: ease,
  css: (t) => `opacity:${t};transform:scale(${0.85 + 0.15 * t})`,
});

/** A message or a field comes in or goes away: the space for it opens or closes. */
export function openDown(node) {
  const style = getComputedStyle(node);
  const gap = parseFloat(getComputedStyle(node.parentElement).rowGap) || 0;
  const [height, top, bottom] = [
    node.offsetHeight,
    parseFloat(style.paddingTop),
    parseFloat(style.paddingBottom),
  ];
  return {
    duration: time(300),
    easing: ease,
    css: (t) =>
      `height:${height * t}px;min-height:0;padding-top:${top * t}px;padding-bottom:${bottom * t}px;` +
      `margin-bottom:${-gap * (1 - t)}px;opacity:${t};overflow:hidden`,
  };
}

/** The next step comes in from the right (1), the one before from the left (-1). */
export const slideFrom = (node, side) => ({
  duration: time(300),
  easing: ease,
  css: (t, u) => `opacity:${t};transform:translateX(${50 * side * u}px)`,
});

/** The same message again: it shakes. */
export const shake = () => ({
  duration: time(220),
  easing: linear,
  css: (t) => `transform:translateX(${5 * Math.sin(t * Math.PI * 2)}px)`,
});

/** The New window goes away. It comes in with CSS. */
export const fadeAway = () => ({ duration: time(180), easing: easeAway, css: (t) => `opacity:${t}` });
export const shrinkAway = () => ({
  duration: time(180),
  easing: easeAway,
  css: (t) => `transform:scale(${0.93 + 0.07 * t})`,
});
/** When something in `watch()` changes, the element goes from its old size to the new one.
    `side` is "height" or "width". */
export function smoothSize(getElement, side, watch) {
  const measure = side === "height" ? "offsetHeight" : "offsetWidth";
  let before;
  let running;
  $effect.pre(() => {
    watch();
    before = getElement()?.[measure];
  });
  $effect(() => {
    watch();
    const element = getElement();
    running?.cancel();
    const now = element?.[measure];
    if (!before || !now || Math.abs(before - now) < 2 || !time(1)) return;
    element.style.overflow = "hidden";
    const animation = element.animate([{ [side]: `${before}px` }, { [side]: `${now}px` }], {
      duration: 300,
      easing: "cubic-bezier(.2, .8, .2, 1)",
    });
    running = animation;
    animation.onfinish = animation.oncancel = () => {
      if (running === animation) element.style.overflow = "";
    };
  });
}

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
        easing: easeAway,
        css: (t) => `left:${x}px;top:${y}px;opacity:${t};transform:scale(${0.85 + 0.15 * t})`,
      };
    },
  };
}
