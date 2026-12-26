<!-- Explains something that has a `data-hint`, like the flask: when you hover over it, or tap it on a phone.
     It also shows every `title`, because browsers wait long before they show one. -->
<script>
  const hasHover = matchMedia("(hover: hover)");

  const TITLE_AFTER_MS = 120; // not while the mouse only passes

  let element = $state.raw(null);
  let text = $state("");
  let box = $state();
  let place = $state({ left: 0, top: 0 });

  const hintAt = (target) => target.closest?.("[data-hint]") ?? null;

  /** Where the mouse is. On a phone, or with the keyboard, there is none: then it is above the thing. */
  let mouse = null;

  /** The element whose title is away for now. Otherwise the browser shows it too. */
  let titled = null;
  let timer;

  function hovered(event) {
    if (event.pointerType === "touch") return;
    // In a frame, like the screen of a desktop, we never hear that the mouse leaves. So a frame has no hint.
    const target = event.target.closest?.("[data-hint], [title]:not(iframe)") ?? null;
    if (
      titled?.element.contains(event.target) &&
      !target?.matches("[data-hint]") &&
      (!target || target === titled.element || target.contains(titled.element))
    )
      return;
    hide();
    if (!target) return;
    mouse = { x: event.clientX, y: event.clientY };
    if (target.matches("[data-hint]")) return show(target, target.dataset.hint);
    if (!target.title || isReadable(target)) return;
    titled = { element: target, title: target.title };
    target.removeAttribute("title");
    timer = setTimeout(() => target.isConnected && show(target, titled.title), TITLE_AFTER_MS);
  }

  /** A title that says what you can read already. */
  const isReadable = (target) =>
    target.textContent.trim() === target.title && target.scrollWidth <= target.clientWidth;

  function show(target, words) {
    text = words;
    element = target;
  }

  function hide() {
    clearTimeout(timer);
    element = null;
    // The page can have given it another title in the meantime.
    if (titled && !titled.element.hasAttribute("title")) titled.element.title = titled.title;
    titled = null;
  }

  $effect(() => {
    if (!element || !box) return;
    text;
    const { offsetWidth: width, offsetHeight: height } = box;
    const target = element.getBoundingClientRect();
    const above = target.top - height - 8;
    const left = mouse ? mouse.x + 12 : target.left + target.width / 2 - width / 2;
    const isTooLow = mouse && mouse.y + 18 + height > innerHeight - 6;
    place = {
      left: Math.max(6, Math.min(innerWidth - width - 6, left)),
      top: mouse ? (isTooLow ? mouse.y - height - 8 : mouse.y + 18) : above > 8 ? above : target.bottom + 8,
    };
    // Gone together with the thing it is about.
    const watcher = new MutationObserver(() => element.isConnected || (element = null));
    watcher.observe(document.body, { childList: true, subtree: true });
    return () => watcher.disconnect();
  });

  function tapped(event) {
    const target = hintAt(event.target);
    if (!target || hasHover.matches) {
      clearTimeout(timer);
      element = null; // the title stays away until the mouse leaves
      return;
    }
    event.preventDefault(); // a tap on the flask only explains, it does not pick
    event.stopPropagation();
    mouse = null;
    if (target === element) element = null;
    else show(target, target.dataset.hint);
  }

  function focused(event) {
    const target = event.target.matches?.(":focus-visible") && event.target.querySelector("[data-hint]");
    if (!target) return (element = null);
    mouse = null;
    show(target, target.dataset.hint);
  }
</script>

<svelte:document onpointerleave={hide} />
<svelte:window
  onblur={hide}
  onpointerover={hovered}
  onpointermove={({ clientX: x, clientY: y }) => mouse && !element && (mouse = { x, y })}
  onfocusin={focused}
  onclickcapture={tapped}
  onscrollcapture={() => (element = null)}
  onhashchange={() => (element = null)}
  onkeydowncapture={(event) => event.key !== "Tab" && (element = null)}
/>

{#if element}
  <div class="hint" bind:this={box} style="left:{place.left}px;top:{place.top}px"><span>{text}</span></div>
{/if}

<style>
  .hint {
    position: fixed;
    z-index: 96;
    width: max-content;
    max-width: min(210px, calc(100vw - 12px));
    padding: 3px 8px;
    font-size: 12.5px;
    line-height: 1.35;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 7px;
    box-shadow: 0 3px 10px var(--shade);
    pointer-events: none;
    animation: fade 0.12s;
  }
  .hint span {
    display: -webkit-box;
    overflow: hidden;
    overflow-wrap: anywhere;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }
</style>
