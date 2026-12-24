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

  /** The element whose title is away for now. Otherwise the browser shows it too. */
  let titled = null;
  let timer;

  function hovered(event) {
    if (event.pointerType === "touch") return;
    const target = event.target.closest?.("[data-hint], [title]") ?? null;
    if (
      titled?.element.contains(event.target) &&
      !target?.matches("[data-hint]") &&
      (!target || target === titled.element || target.contains(titled.element))
    )
      return;
    hide();
    if (!target) return;
    if (target.matches("[data-hint]")) return show(target, target.dataset.hint);
    if (!target.title) return;
    titled = { element: target, title: target.title };
    target.removeAttribute("title");
    timer = setTimeout(() => target.isConnected && show(target, titled.title), TITLE_AFTER_MS);
  }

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
    const target = element.getBoundingClientRect();
    const above = target.top - box.offsetHeight - 10;
    const left = target.left + target.width / 2 - box.offsetWidth / 2;
    place = {
      left: Math.max(10, Math.min(innerWidth - box.offsetWidth - 10, left)),
      top: above > 8 ? above : target.bottom + 10,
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
    if (target === element) element = null;
    else show(target, target.dataset.hint);
  }

  function focused(event) {
    const target = event.target.matches?.(":focus-visible") && event.target.querySelector("[data-hint]");
    if (target) show(target, target.dataset.hint);
    else element = null;
  }
</script>

<svelte:window
  onpointerover={hovered}
  onfocusin={focused}
  onclickcapture={tapped}
  onscrollcapture={() => (element = null)}
  onhashchange={() => (element = null)}
  onkeydowncapture={(event) => event.key !== "Tab" && (element = null)}
/>

{#if element}
  <div class="hint" bind:this={box} style="left:{place.left}px;top:{place.top}px">{text}</div>
{/if}

<style>
  .hint {
    position: fixed;
    z-index: 96;
    width: max-content;
    max-width: min(230px, calc(100vw - 20px));
    padding: 9px 12px;
    font-size: 13.5px;
    line-height: 1.4;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 11px;
    box-shadow: 0 8px 24px var(--shade);
    pointer-events: none;
    animation: fade 0.15s;
  }
</style>
