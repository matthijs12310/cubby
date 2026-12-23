/** How things move. For `in:`, `out:`, `transition:` and `animate:` in the components. */
import { cubicIn, linear } from "svelte/easing";

/** `still`: nothing moves now. `isSwitching`: another server comes in, see server/switch-server.js. */
export const motion = { still: false, isSwitching: false };

export const lessMotion = matchMedia("(prefers-reduced-motion: reduce)");
const time = (ms) => (motion.still || lessMotion.matches ? 0 : ms);

/** After a refresh nothing moves, also not what comes from Modal a moment later. */
export function holdStill() {
  motion.still = true;
  document.documentElement.classList.add("refreshed");
  setTimeout(moveAgain, 4000); // Modal does not answer
}

export function moveAgain() {
  if (!document.documentElement.classList.contains("refreshed")) return;
  void document.body.offsetWidth; // the browser must see the last changes first, or they still move
  motion.still = false;
  // Without this, what CSS moves would start now.
  for (const animation of document.getAnimations())
    if (animation.effect.getComputedTiming().endTime !== Infinity) animation.finish();
  document.documentElement.classList.remove("refreshed");
}

/** cubic-bezier(x1, y1, x2, y2) of CSS, for Svelte. */
function curveOf(x1, y1, x2, y2) {
  const curve = (t, a, b) => 3 * (1 - t) ** 2 * t * a + 3 * (1 - t) * t ** 2 * b + t ** 3;
  return (x) => {
    let low = 0;
    let high = 1;
    for (let i = 0; i < 20; i++) {
      const middle = (low + high) / 2;
      if (curve(middle, x1, x2) < x) low = middle;
      else high = middle;
    }
    return curve((low + high) / 2, y1, y2);
  };
}

/** The same curve as --ease in web/style.css: fast first, then slow. */
const ease = curveOf(0.2, 0.8, 0.2, 1);

/** For what goes away: slow first, then fast. */
const easeAway = (t) => 1 - cubicIn(1 - t);

/** Other words fade in. */
export const fadeIn = () => ({ duration: time(350), easing: linear, css: (t) => `opacity:${t}` });

/** The first lines of a list come in one by one. */
export const riseIn = (node, index = 0) => ({
  delay: time(Math.min(index, 10) * 30),
  duration: time(350),
  easing: ease,
  css: (t, u) => `opacity:${t};transform:translateY(${8 * u}px)`,
});

/** Something small that is new: it gets a bit too big first. */
export const popIn = () => ({
  duration: time(350),
  easing: linear,
  css: (t) => `transform:scale(${t < 0.7 ? (t / 0.7) * 1.15 : 1.15 - ((t - 0.7) / 0.3) * 0.15})`,
});

/** Another icon or button at the same place. */
export const swapIn = () => ({
  duration: time(220),
  easing: ease,
  css: (t) => `opacity:${t};transform:scale(${0.6 + 0.4 * t})`,
});

/** A bubble goes away. */
export const bubbleAway = () => ({
  duration: time(160),
  easing: easeAway,
  css: (t) => `opacity:${t};transform:scale(${0.9 + 0.1 * t})`,
});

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
  const [above, under] = [parseFloat(style.marginTop) || 0, parseFloat(style.marginBottom) || 0];
  return {
    duration: time(300),
    easing: ease,
    css: (t) =>
      `height:${height * t}px;min-height:0;padding-top:${top * t}px;padding-bottom:${bottom * t}px;` +
      `margin-top:${above * t}px;margin-bottom:${under * t - gap * (1 - t)}px;opacity:${t};overflow:hidden`,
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
    const old = before;
    // First let the things that go away take their own place (fadeAtPlace), so they do not count.
    queueMicrotask(() => resize(getElement(), old));
  });

  function resize(element, before) {
    running?.cancel();
    const now = element?.[measure];
    if (before === undefined || !now || Math.abs(before - now) < 2 || !time(1)) return;
    element.style.overflow = "hidden";
    const animation = element.animate([{ [side]: `${before}px` }, { [side]: `${now}px` }], {
      duration: 300,
      easing: "cubic-bezier(.2, .8, .2, 1)",
    });
    running = animation;
    animation.onfinish = animation.oncancel = () => {
      if (running === animation) element.style.overflow = "";
    };
  }
}

/** Opens or closes sideways, together with the space next to it. */
export function openSideways(node) {
  const width = node.offsetWidth;
  const style = getComputedStyle(node);
  const [left, right] = [parseFloat(style.paddingLeft), parseFloat(style.paddingRight)];
  const gap = parseFloat(getComputedStyle(node.parentElement).columnGap) || 0;
  return {
    duration: time(300),
    easing: ease,
    css: (t) =>
      `width:${width * t}px;min-width:0;padding-left:${left * t}px;padding-right:${right * t}px;` +
      `margin-left:${-gap * (1 - t)}px;opacity:${t};overflow:hidden`,
  };
}

/** For the cards in a list: they move to their new place (`animate:`), and fade away at their old one (`out:`).
    Call `remember` just before the list changes.
    It uses the place inside the list, so a list that moves itself does not move its cards twice. */
export function placesIn(getList) {
  const places = new WeakMap();
  const placeOf = (node) => ({ x: node.offsetLeft, y: node.offsetTop });
  /** With the movement it is in now: a second change can come while it still moves. */
  const placeOnScreen = (node) => {
    const { m41, m42 } = new DOMMatrix(getComputedStyle(node).transform);
    const { x, y } = placeOf(node);
    return { x: x + m41, y: y + m42 };
  };
  return {
    remember() {
      for (const node of getList()?.children ?? []) places.set(node, placeOnScreen(node));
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

/** For {@attach}: a bar fills up to `part` (0 to 1). The speed is in its CSS. */
export const fillTo = (part) => (bar) => {
  void bar.offsetWidth; // the browser must see the start first, or it does not move
  bar.style.transform = `scaleX(${part})`;
};

/** A page or a tab opens: its cards come in one by one (.enter in web/style.css). */
export function openOneByOne(element) {
  if (!element || motion.still || motion.isSwitching) return;
  element.classList.remove("enter");
  void element.offsetWidth;
  element.classList.add("enter");
  clearTimeout(opening.get(element));
  opening.set(
    element,
    setTimeout(() => element.classList.remove("enter"), 800),
  );
}
const opening = new WeakMap();

/** For {@attach} on the green block behind buttons: it slides to the picked one.
    `selector` finds that button, `watch()` reads what can change. */
export function followPicked(selector, watch) {
  let last = null;
  const styleOf = ({ x, y, width, height, opacity }) => ({
    opacity,
    width: `${width}px`,
    height: `${height}px`,
    transform: `translate(${x}px, ${y}px)`,
  });

  return (block) => {
    watch();
    const group = block.parentElement;

    function placeNow() {
      const button = group.querySelector(selector);
      if (!button) return { ...(last ?? { x: 0, y: 0, width: 0, height: 0 }), opacity: 0 };
      return {
        x: button.offsetLeft,
        y: button.offsetTop,
        width: button.offsetWidth,
        height: button.offsetHeight,
        opacity: 1,
      };
    }

    function hasMoved() {
      const now = placeNow();
      return Object.keys(now).some((side) => Math.abs(now[side] - last[side]) >= 0.5);
    }

    function go(isSmooth) {
      if (!group.offsetWidth) return; // not in sight
      const from = getComputedStyle(block);
      const start = {
        opacity: from.opacity,
        width: from.width,
        height: from.height,
        transform: from.transform,
      };
      const wasThere = last !== null;
      const wasVisible = last?.opacity > 0;
      const next = placeNow();
      block.getAnimations().forEach((animation) => animation.cancel());
      Object.assign(block.style, styleOf(next));
      const isSame = last && Object.keys(next).every((side) => Math.abs(next[side] - last[side]) < 0.5);
      last = next;
      if (!isSmooth || !wasThere || isSame || !time(1)) return;
      const end = styleOf(next);
      block.animate([wasVisible ? start : { ...end, opacity: 0 }, end], {
        duration: 300,
        easing: "cubic-bezier(.2, .8, .2, 1)",
      });
    }

    go(true);
    // The first time is right after go(true). Then it only moves when the page was not ready yet, or it stops the sliding.
    let isFirst = true;
    const watcher = new ResizeObserver(() => {
      if (!isFirst || last === null || hasMoved()) go(false);
      isFirst = false;
    });
    watcher.observe(group);
    return () => watcher.disconnect();
  };
}

/** Another folder comes in from the right (1), or from the left (-1) when you go back. */
export const slideInFolder = (node, side) => ({
  duration: side ? time(300) : 0,
  easing: ease,
  css: (t, u) => `opacity:${t};transform:translateX(${40 * side * u}px)`,
});

/** The old folder goes the other way, at the place where it was. `get()` gives {direction, scrolled}. */
export function slideOutFolder(node, get) {
  const { direction, scrolled } = get();
  takeOutOfFlow(node, scrolled);
  return {
    duration: time(140),
    easing: linear,
    css: (t, u) => `opacity:${t};transform:translateX(${-40 * direction * u}px)`,
  };
}

/** The name of a folder you left. */
export const fadeAtPlace = (node) => {
  takeOutOfFlow(node); // at once, so smoothSize sees the new size
  return { duration: time(140), easing: linear, css: (t) => `opacity:${t}` };
};

/** The name of the folder you opened. */
export function fadeFromLeft(node) {
  node.removeAttribute("style"); // it was going away (fadeAtPlace), but you went back
  return {
    duration: time(300),
    easing: ease,
    css: (t, u) => `opacity:${t};transform:translateX(${-10 * u}px)`,
  };
}

/** Two pages next to each other: both go along together. `side` is where this one comes from or goes to. */
export const slidePage = (node, side) => ({
  duration: time(380),
  easing: easePage,
  css: (t, u) => `transform:translateX(${node.parentElement.offsetWidth * side * u}px)`,
});
const easePage = curveOf(0.3, 0.7, 0.1, 1);

/** One page fades into the other. */
export const fadePage = () => ({ duration: time(220), easing: linear, css: (t) => `opacity:${t}` });

/** What goes away no longer takes space, so the new one is at its place at once. */
export function takeOutOfFlow(node, up = 0) {
  const { offsetLeft: left, offsetTop: top, offsetWidth: width } = node;
  Object.assign(node.style, {
    position: "absolute",
    left: `${left}px`,
    top: `${top - up}px`,
    width: `${width}px`,
  });
}
