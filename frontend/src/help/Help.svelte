<!-- The panel with guides: at the side, on a phone from below. First the ones for the open page. -->
<script>
  import { onMount, untrack } from "svelte";
  import Details from "../components/Details.svelte";
  import Icon from "../components/Icon.svelte";
  import Notice from "../components/Notice.svelte";
  import { bubble } from "../lib/bubble.svelte.js";
  import { fadePage, slidePage, takeOutOfFlow } from "../lib/motion.svelte.js";
  import { page } from "../lib/page.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";
  import { help } from "./help.svelte.js";

  const LISTS = { steps: "ol", points: "ul" };
  const phone = matchMedia("(max-width:760px)");

  const here = $derived((help.guides ?? []).filter((guide) => guide.page === help.pageName));
  const others = $derived((help.guides ?? []).filter((guide) => guide.page !== help.pageName));

  /** What is in the panel. A guide stays when you go to another page, so you can do its steps. */
  const content = $derived(help.guide ? `guide ${help.guideName}` : `list ${help.pageName} ${!!help.guides}`);
  let previous = "";
  const direction = $derived.by(() => {
    const isGuide = content.startsWith("guide");
    const wasGuide = previous.startsWith("guide");
    previous = content;
    return isGuide === wasGuide ? 0 : isGuide ? 1 : -1;
  });
  const comeIn = (node) => (direction ? slidePage(node, direction) : fadePage(node));
  function goAway(node) {
    takeOutOfFlow(node, panel.scrollTop);
    return () => (direction ? slidePage(node, -direction) : fadePage(node));
  }

  let panel = $state();
  let returnTo = "";

  onMount(() => {
    const timer = setTimeout(() => help.load(), 2500); // after the page itself, so the first press is quick
    return () => clearTimeout(timer);
  });

  // The keyboard goes along.
  let wasOpen = help.isOpen;
  $effect(() => {
    if (help.isOpen && !wasOpen) panel.querySelector("button")?.focus({ preventScroll: true });
    if (!help.isOpen && wasOpen && panel.contains(document.activeElement))
      help.openedBy?.focus({ preventScroll: true });
    wasOpen = help.isOpen;
  });
  function focusAfter(selector) {
    requestAnimationFrame(() => panel.querySelector(selector)?.focus({ preventScroll: true }));
  }

  function openGuide(name) {
    help.guideName = returnTo = name;
    panel.scrollTop = 0;
    focusAfter("[aria-label=Back]");
  }
  function back() {
    help.guideName = "";
    panel.scrollTop = 0;
    focusAfter(`[data-guide="${CSS.escape(returnTo)}"]`);
  }

  // On a phone it is over the page, so it closes when you go to another one.
  $effect(() => {
    page.name;
    if (phone.matches) untrack(() => help.close());
  });

  function keyPressed(event) {
    if (event.key === "Escape" && !wizard.isVisible && !bubble.now) help.close();
  }
</script>

<svelte:window onkeydown={keyPressed} />

{#snippet closeButton()}
  <button
    type="button"
    class="btn compact square"
    title="Close"
    aria-label="Close"
    onclick={() => help.close()}
  >
    <Icon name="x" size={16} />
  </button>
{/snippet}

{#snippet list(guides)}
  <div class="guides">
    {#each guides as { name, icon }}
      <button type="button" class="guide" data-guide={name} onclick={() => openGuide(name)}>
        <Icon name={icon} size={19} /><span>{name}</span><i class="arrow"></i>
      </button>
    {/each}
  </div>
{/snippet}

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class={["veil", { on: help.isOpen }]} onclick={() => help.close()}></div>
<aside
  class={["help", { open: help.isOpen }]}
  id="help"
  aria-label="Help"
  inert={!help.isOpen}
  bind:this={panel}
>
  <div class="inside">
    {#key content}
      <div class="content" in:comeIn out:goAway>
        {#if help.guide}
          <div class="top">
            <button type="button" class="btn compact square" title="Back" aria-label="Back" onclick={back}>
              <i class="arrow back"></i>
            </button>
            <h2>{help.guide.name}</h2>
            {@render closeButton()}
          </div>
          <div class="text">
            {#each help.guide.blocks as { kind, lines }}
              {#if LISTS[kind]}
                <svelte:element this={LISTS[kind]} class={kind}>
                  {#each lines as line}<li>{@html line}</li>{/each}
                </svelte:element>
              {:else}
                <p class={{ "good-to-know": kind === "tip" }}>{@html lines[0]}</p>
              {/if}
            {/each}
          </div>
        {:else}
          <div class="top">
            <h2>Help</h2>
            {@render closeButton()}
          </div>
          {#if help.guides}
            {@render list(here)}
            <div class="rest">
              <Details title="More" bind:isOpen={help.isMoreOpen}>{@render list(others)}</Details>
            </div>
          {:else if help.problem}<Notice
              kind="bad"
              title="The help could not be loaded"
              text={help.problem}
            />{/if}
        {/if}
      </div>
    {/key}
  </div>
</aside>

<style>
  .help {
    --w: 340px;
    flex: none;
    width: 0;
    overflow: hidden auto;
    visibility: hidden;
    background: var(--side);
    transition:
      width 0.34s var(--ease),
      visibility 0s 0.34s;
  }
  .open {
    width: var(--w);
    visibility: visible;
    transition-delay: 0s;
  }
  .veil {
    display: none;
  }
  .inside {
    position: relative;
    width: var(--w);
    min-height: 100%;
    padding: 18px;
    overflow: clip;
    border-left: 1px solid var(--line);
  }
  .top {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 14px;
  }
  h2 {
    flex: 1;
    font-size: 18px;
    line-height: 1.25;
  }

  /* The list */
  .guides {
    display: grid;
    gap: 7px;
  }
  .guide {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 50px;
    padding: 0 14px;
    font-weight: 600;
    border: 1px solid var(--line);
    border-radius: 12px;
    transition:
      background-color 0.2s,
      border-color 0.15s,
      transform 0.14s;
  }
  .guide:hover {
    background: var(--card);
  }
  .guide:active {
    transform: scale(0.98);
  }
  .guide > :global(.icon) {
    color: var(--accent);
  }
  .guide span {
    flex: 1;
  }
  .rest {
    margin-top: 12px;
  }
  .rest .guides {
    padding-top: 6px;
  }

  /* A guide */
  .text {
    display: grid;
    gap: 16px;
    line-height: 1.5;
  }
  .text :global(code) {
    padding: 2px 6px;
    font-family: var(--mono);
    font-size: 0.9em;
    background: var(--field);
    border-radius: 6px;
  }
  .steps,
  .points {
    display: grid;
    gap: 12px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .steps {
    counter-reset: step;
  }
  .steps li {
    position: relative;
    min-height: 26px;
    padding: 2px 0 0 38px;
    counter-increment: step;
  }
  .steps li::before {
    content: counter(step);
    position: absolute;
    left: 0;
    top: 0;
    display: grid;
    place-items: center;
    width: 26px;
    height: 26px;
    color: var(--accent);
    font-size: 14px;
    font-weight: 700;
    background: var(--soft);
    border-radius: 9px;
  }
  .points li {
    position: relative;
    padding-left: 16px;
  }
  .points li::before {
    content: "";
    position: absolute;
    left: 1px;
    top: 0.62em;
    width: 6px;
    height: 6px;
    background: var(--accent);
    border-radius: 50%;
  }
  .good-to-know {
    padding: 11px 14px;
    color: var(--dim);
    font-size: 14.5px;
    background: var(--field);
    border-radius: 12px;
  }
  .good-to-know :global(b) {
    color: var(--ink);
  }

  /* Small computers: over the page */
  @media (max-width: 1100px) and (min-width: 761px) {
    .help {
      position: fixed;
      inset: 0 0 0 auto;
      z-index: 21;
      width: var(--w);
      transform: translateX(100%);
      transition:
        transform 0.34s var(--ease),
        visibility 0s 0.34s;
    }
    .open {
      transform: none;
      transition-delay: 0s;
      box-shadow: -14px 0 40px var(--shade);
    }
  }
  /* Phones: from below */
  @media (max-width: 760px) {
    .veil {
      position: fixed;
      inset: 0;
      z-index: 6;
      display: block;
      visibility: hidden;
      background: var(--veil);
      opacity: 0;
      transition:
        opacity 0.3s,
        visibility 0s 0.3s;
    }
    .veil.on {
      visibility: visible;
      opacity: 1;
      transition-delay: 0s;
    }
    .help {
      --w: 100%;
      position: fixed;
      inset: auto 0 0 0;
      z-index: 7;
      width: auto;
      height: 78dvh;
      transform: translateY(102%);
      border-top: 1px solid var(--line);
      border-radius: 20px 20px 0 0;
      overscroll-behavior: contain;
      transition:
        transform 0.36s var(--ease),
        visibility 0s 0.36s;
    }
    .open {
      transform: none;
      transition-delay: 0s;
    }
    .inside {
      padding-bottom: calc(24px + env(safe-area-inset-bottom));
      border: 0;
    }
  }
</style>
