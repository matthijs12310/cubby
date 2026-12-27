<!-- A list on the left, and the picked one on the right. On a phone first the list, and a press opens the page. -->
<script>
  import Icon from "./Icon.svelte";
  import { followPicked, slideFrom } from "../lib/motion.svelte.js";
  import { screen } from "../lib/screen.svelte.js";

  let {
    /** {id, name, icon, detail, isRed}. `detail` is at the end of the line. */
    items,
    /** The id in the address, or "". */
    picked,
    onpick,
    /** On a phone, for the button that goes back to the list. */
    title,
    /** Gets the id. */
    children,
  } = $props();

  const isKnown = $derived(items.some(({ id }) => id === picked));
  const shown = $derived(isKnown ? picked : screen.isPhone ? "" : items[0]?.id);

  // On a phone the page comes from the right, and the list from the left when you go back.
  let hasMoved = $state(false);
  const from = (side) => (hasMoved && screen.isPhone ? side : 0);
  function pick(id) {
    hasMoved = true;
    onpick(id);
  }
</script>

<div class="list-and-page" data-tab-body>
  {#if !screen.isPhone || !shown}
    <nav class="card" aria-label={title} in:slideFrom={from(-1)}>
      <u
        aria-hidden="true"
        {@attach followPicked("[aria-current=true]", () => [shown, items.map(({ id }) => id).join()])}
      ></u>
      {#each items as { id, name, icon, detail, isRed } (id)}
        <button
          type="button"
          class={{ red: isRed }}
          aria-current={id === shown}
          data-part-id={id}
          onclick={() => id !== shown && pick(id)}
        >
          <Icon name={icon} /><span class="grow one-line">{name}</span>
          {#if detail}<span class="detail">{detail}</span>{/if}
          <i class="arrow"></i>
        </button>
      {/each}
    </nav>
  {/if}
  {#if shown}
    <div class="page" in:slideFrom={from(1)}>
      {#if screen.isPhone}
        <button type="button" class="to-list" onclick={() => pick("")}
          ><i class="arrow back"></i>{title}</button
        >
      {/if}
      {#key shown}<div class="shown" in:slideFrom={hasMoved && !screen.isPhone ? 0.4 : 0}>
          {@render children(shown)}
        </div>{/key}
    </div>
  {/if}
</div>

<style>
  .list-and-page {
    display: grid;
    grid-template-columns: minmax(230px, 290px) minmax(0, 1fr);
    gap: 14px;
    flex: 1;
    min-height: 0;
    align-items: start;
  }
  nav {
    position: relative;
    display: flex;
    flex-direction: column;
    gap: 2px;
    max-height: calc(100dvh - 170px - var(--notice, 0px) - var(--restart, 0px));
    padding: 8px;
    overflow: hidden auto;
  }
  u {
    position: absolute;
    left: 0;
    top: 0;
    border-radius: 10px;
    background: var(--soft);
  }
  nav button {
    position: relative;
    flex: none;
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 48px;
    padding: 0 12px;
    text-align: left;
    border-radius: 10px;
    transition: color 0.2s;
  }
  nav button > :global(.icon) {
    color: var(--dim);
    transition: color 0.2s;
  }
  nav button:hover,
  nav [aria-current="true"],
  nav [aria-current="true"] > :global(.icon) {
    color: var(--accent);
  }
  nav .red,
  nav .red:hover,
  nav .red > :global(.icon) {
    color: var(--stop);
  }
  .detail {
    flex: none;
    color: var(--dim);
    font-size: 13.5px;
  }
  nav .arrow {
    display: none;
  }
  .page,
  .shown {
    min-width: 0;
  }
  .to-list {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 44px;
    margin-bottom: 4px;
    padding: 0 8px 0 2px;
    color: var(--dim);
    font-weight: 500;
  }
  @media (min-width: 761px) and (max-width: 1010px) {
    .list-and-page {
      grid-template-columns: 200px minmax(0, 1fr);
    }
    /* Under the name, so that one is never cut */
    nav button:has(.detail) {
      flex-wrap: wrap;
      gap: 0 12px;
      padding: 6px 12px;
    }
    .detail {
      flex-basis: 100%;
      padding-left: 32px;
    }
  }
  @media (max-width: 760px) {
    .list-and-page {
      display: block;
    }
    nav {
      max-height: none;
      padding: 4px 6px;
    }
    nav button {
      min-height: 56px;
      font-size: 16px;
    }
    nav .arrow {
      display: block;
    }
    u {
      display: none;
    }
  }
</style>
