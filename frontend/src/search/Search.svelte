<!-- The search window: type, and go there with Enter or a press. It opens with / or its button in the menu. -->
<script>
  import Icon from "../components/Icon.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import { bubble } from "../lib/bubble.svelte.js";
  import { fadeAway, followPicked, shrinkAway, smoothSize } from "../lib/motion.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";
  import { find, search } from "./search.svelte.js";

  let typed = $state("");
  let picked = $state(0);
  const found = $derived(search.isOpen ? find(typed) : []);
  const current = $derived(Math.min(picked, found.length - 1));

  let input = $state();
  let list = $state();
  smoothSize(
    () => list,
    "height",
    () => found.length,
  );

  let cameFrom = null;
  $effect(() => {
    if (!input) return;
    cameFrom = document.activeElement;
    input.focus({ preventScroll: true });
  });

  function close({ isBack = true } = {}) {
    search.close();
    if (isBack) cameFrom?.focus?.({ preventScroll: true });
  }

  function go(item) {
    close({ isBack: false });
    item.go();
  }

  function move(step) {
    if (!found.length) return;
    picked = (current + step + found.length) % found.length;
    requestAnimationFrame(() =>
      list?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }),
    );
  }

  const isTyping = ({ target }) =>
    target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName);

  function keyPressed(event) {
    if (!search.isOpen) {
      const isSlash = event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey;
      if (!isSlash || isTyping(event) || wizard.isVisible || bubble.now) return;
      event.preventDefault();
      typed = "";
      picked = 0;
      search.open();
      return;
    }
    const act = {
      Escape: () => close(),
      ArrowDown: () => move(1),
      ArrowUp: () => move(-1),
      Enter: () => !event.isComposing && found[current] && go(found[current]),
      Tab: () => {}, // the keyboard stays in the window
    }[event.key];
    if (!act) return;
    event.preventDefault();
    event.stopPropagation(); // the guides behind it stay open
    act();
  }
</script>

<svelte:window onkeydowncapture={keyPressed} />

{#if search.isOpen}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    class="veil"
    out:fadeAway
    onmousedown={(event) => event.target === event.currentTarget && close()}
    onoutroend={() => (typed = "")}
  >
    <div class="window" role="dialog" aria-modal="true" aria-label="Search" out:shrinkAway>
      <div class="top">
        <Icon name="search" size={20} />
        <input
          bind:this={input}
          bind:value={typed}
          oninput={() => {
            picked = 0;
            list.scrollTop = 0;
          }}
          type="text"
          role="combobox"
          aria-label="Search"
          aria-expanded="true"
          aria-controls="found"
          aria-activedescendant={found[current] ? `found-${current}` : undefined}
          placeholder="Search"
          autocomplete="off"
          autocapitalize="off"
          spellcheck="false"
          enterkeyhint="go"
        />
        <button
          type="button"
          class="btn compact square"
          title="Close"
          aria-label="Close"
          onclick={() => close()}><Icon name="x" size={16} /></button
        >
      </div>
      <div class="list" id="found" role="listbox" aria-label="Found" bind:this={list}>
        <u {@attach followPicked("[aria-selected=true]", () => [current, found])}></u>
        {#each found as item, index (item.id)}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_interactive_supports_focus -->
          <div
            class="item"
            id="found-{index}"
            role="option"
            aria-selected={index === current}
            onmousemove={() => (picked = index)}
            onclick={() => go(item)}
          >
            {#if item.server}<ServerIcon server={item.server} />{:else}<Icon name={item.icon} />{/if}
            <span class="name">{item.name}</span>
            {#if item.detail}<span class="detail">{item.detail}</span>{/if}
            {#if item.color != null}<i class="dot {item.color}"></i>{/if}
          </div>
        {:else}
          <p class="dim">Nothing found</p>
        {/each}
      </div>
    </div>
  </div>
{/if}

<style>
  .veil {
    position: fixed;
    inset: 0;
    z-index: 30;
    display: grid;
    justify-items: center;
    align-items: start;
    padding: min(14vh, 130px) 16px 16px;
    background: var(--veil);
    animation: fade 0.2s;
  }
  .window {
    display: flex;
    flex-direction: column;
    width: min(600px, 100%);
    max-height: min(560px, 74dvh);
    overflow: hidden;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 18px;
    animation: grow 0.22s cubic-bezier(0.2, 0.9, 0.2, 1);
  }
  .top {
    flex: none;
    display: flex;
    align-items: center;
    gap: 12px;
    height: 60px;
    padding: 0 12px 0 20px;
    color: var(--dim);
    border-bottom: 1px solid var(--line);
  }
  input {
    flex: 1;
    min-width: 0;
    height: 100%;
    padding: 0;
    color: var(--ink);
    font: inherit;
    font-size: 17px;
    background: none;
    border: 0;
    outline: 0;
  }
  .list {
    position: relative;
    padding: 8px;
    overflow: hidden auto;
    overscroll-behavior: contain;
  }
  u {
    position: absolute;
    left: 0;
    top: 0;
    border-radius: 10px;
    background: var(--soft);
  }
  .item {
    position: relative;
    flex: none; /* a long list scrolls */
    display: flex;
    align-items: center;
    gap: 12px;
    height: 46px;
    padding: 0 12px;
    border-radius: 10px;
    cursor: pointer;
  }
  .item[aria-selected="true"] {
    color: var(--accent);
  }
  .item :global(.icon) {
    flex: none;
  }
  .name,
  .detail {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .name {
    flex: 1 1 auto;
  }
  .detail {
    flex: none;
    max-width: 45%;
    color: var(--dim);
    font-size: 13.5px;
  }
  p {
    margin: 0;
    padding: 14px 12px;
  }
  @media (max-width: 760px) {
    /* At the top, so the keyboard does not cover it */
    .veil {
      padding: calc(10px + env(safe-area-inset-top)) 10px 10px;
    }
    .window {
      max-height: calc(100dvh - 40px - env(safe-area-inset-top));
    }
    .item {
      height: 50px;
    }
  }
  @keyframes fade {
    from {
      opacity: 0;
    }
  }
  @keyframes grow {
    from {
      opacity: 0;
      transform: scale(0.96) translateY(-8px);
    }
  }
</style>
