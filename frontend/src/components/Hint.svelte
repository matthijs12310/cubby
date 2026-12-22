<!-- Explains something that has a `data-hint`, like the flask: when you hover over it, or tap it on a phone. -->
<script>
  const hasHover = matchMedia("(hover: hover)");

  let element = $state.raw(null);
  let box = $state();
  let place = $state({ left: 0, top: 0 });

  const hintAt = (target) => target.closest?.("[data-hint]") ?? null;

  $effect(() => {
    if (!element || !box) return;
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
    if (!target || hasHover.matches) return (element = null);
    event.preventDefault(); // a tap on the flask only explains, it does not pick
    event.stopPropagation();
    element = target === element ? null : target;
  }

  function focused(event) {
    element = event.target.matches?.(":focus-visible") ? event.target.querySelector("[data-hint]") : null;
  }
</script>

<svelte:window
  onpointerover={(event) => event.pointerType !== "touch" && (element = hintAt(event.target))}
  onfocusin={focused}
  onclickcapture={tapped}
  onscrollcapture={() => (element = null)}
  onhashchange={() => (element = null)}
  onkeydowncapture={(event) => event.key !== "Tab" && (element = null)}
/>

{#if element}
  <div class="hint" bind:this={box} style="left:{place.left}px;top:{place.top}px">{element.dataset.hint}</div>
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
