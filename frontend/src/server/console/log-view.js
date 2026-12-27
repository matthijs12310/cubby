/** Shows the log. New lines glide in at the bottom. Only your own hand stops that: the wheel, a finger, the scrollbar or
    the keys. It goes on when you are at the bottom again. */
import { lessMotion } from "../../lib/motion.svelte.js";

const MOST_LETTERS = 300_000;
const MOST_PARTS = 500;
const KEEP_LETTERS = 200_000;
/** Safari on a Mac sometimes scrolls the page instead of the log, so there we move the log ourselves. */
const IS_SAFARI = "GestureEvent" in window;
/** So many letters come back when you open the console again. */
const REMEMBER_LETTERS = 30_000;

export class LogView {
  #element;
  #isFollowing = true;
  #isGliding = false;
  #stopListening = new AbortController();
  #sizeWatcher;

  /** `element` is the <pre>. `text` is what was in it before. */
  constructor(element, text = "") {
    this.#element = element;
    element.textContent = text;
    this.#jumpDown();
    this.#listenToHand();
    // Another size of the window.
    this.#sizeWatcher = new ResizeObserver(() => this.#isFollowing && !this.#isGliding && this.#jumpDown());
    this.#sizeWatcher.observe(element);
  }

  destroy() {
    this.#isGliding = false;
    this.#stopListening.abort();
    this.#sizeWatcher.disconnect();
  }

  get text() {
    return this.#element.textContent.slice(-REMEMBER_LETTERS);
  }

  /** The first lines come in together, like a card. */
  addFirst(text) {
    this.addNow(text);
    if (lessMotion.matches || !this.#isFollowing) return;
    const frames = [
      { opacity: 0, transform: "translateY(14px)" },
      { opacity: 1, transform: "none" },
    ];
    this.#element.animate(frames, { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" });
  }

  /** New lines fade in and push the others up. */
  add(text) {
    if (lessMotion.matches) return this.addNow(text);
    const part = document.createElement("span");
    part.textContent = text;
    this.#element.append(part);
    part.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260, easing: "ease-out" }).onfinish = () =>
      part.replaceWith(text);
    this.#forgetOld();
    if (this.#isFollowing) this.#glideDown();
  }

  addNow(text) {
    this.#element.append(text);
    this.#forgetOld();
    if (this.#isFollowing) this.#jumpDown();
  }

  #forgetOld() {
    const { childNodes, textContent } = this.#element;
    if (childNodes.length > MOST_PARTS || textContent.length > MOST_LETTERS)
      this.#element.textContent = textContent.slice(-KEEP_LETTERS);
  }

  get #bottom() {
    return this.#element.scrollHeight - this.#element.clientHeight;
  }

  #jumpDown() {
    this.#element.scrollTop = this.#bottom;
  }

  /** It always catches up fast, also when there are many lines. */
  #glideDown() {
    const element = this.#element;
    if (this.#isGliding) return;
    if (!element.offsetHeight) return this.#jumpDown();
    this.#isGliding = true;
    let place = element.scrollTop;
    let last = performance.now();

    const step = (now) => {
      if (!this.#isGliding) return;
      const seconds = Math.min(0.05, Math.max(0, now - last) / 1000);
      last = now;
      place = Math.max(place, this.#bottom - element.clientHeight); // never more than one screen behind
      place += (this.#bottom - place) * (1 - Math.exp(-13 * seconds));
      if (this.#bottom - place < 0.6) {
        this.#isGliding = false;
        return this.#jumpDown();
      }
      element.scrollTop = place;
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  #listenToHand() {
    const element = this.#element;
    const listen = (name, action, target = element) =>
      target.addEventListener(name, action, { passive: true, signal: this.#stopListening.signal });
    const stop = () => {
      if (element.scrollHeight <= element.clientHeight) return;
      this.#isGliding = this.#isFollowing = false;
    };

    listen("wheel", (event) => event.deltaY < 0 && !event.ctrlKey && stop());
    if (IS_SAFARI) {
      const scroll = (event) => {
        const isSideways = Math.abs(event.deltaX) > Math.abs(event.deltaY);
        if (event.ctrlKey || isSideways || element.scrollHeight <= element.clientHeight) return;
        event.preventDefault();
        element.scrollTop += event.deltaY;
      };
      element.addEventListener("wheel", scroll, { passive: false, signal: this.#stopListening.signal });
    }
    listen("keydown", (event) => ["ArrowUp", "PageUp", "Home"].includes(event.key) && stop());

    let fingerAt = 0;
    listen("touchstart", (event) => (fingerAt = event.touches[0].clientY));
    listen("touchmove", (event) => event.touches[0].clientY > fingerAt + 4 && stop());

    let isOnScrollbar = false;
    listen("pointerdown", (event) => {
      isOnScrollbar = event.pointerType === "mouse" && event.offsetX >= element.clientWidth;
    });
    listen("pointerup", () => (isOnScrollbar = false), window);

    let lastPlace = 0;
    listen("scroll", () => {
      const isUp = element.scrollTop < lastPlace;
      lastPlace = element.scrollTop;
      if (isOnScrollbar && isUp) stop();
      if (!isUp && this.#bottom - element.scrollTop < 24) this.#isFollowing = true;
    });
  }
}
