<!-- The cards of one kind of service, and the button to add one. Cards come in, go away and move to their new place. -->
<script>
  import Icon from "../components/Icon.svelte";
  import { growIn, placesIn, smoothSize } from "../lib/motion.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";
  import ServiceCard from "./ServiceCard.svelte";

  let { cards, canAdd = false } = $props();

  const items = $derived(canAdd ? [...cards, { key: "+", isAddButton: true }] : cards);

  let list = $state();
  const places = placesIn(() => list);
  $effect.pre(() => {
    items;
    places.remember();
  });
  smoothSize(
    () => list,
    "height",
    () => items.length,
  );
</script>

<div class="cards" bind:this={list}>
  {#each items as item, index (item.key)}
    <div
      class="place"
      style:--delay="{0.05 * (item.isAddButton ? 5 : Math.min(index, 5))}s"
      in:growIn
      out:places.leave
      animate:places.move
    >
      {#if item.isAddButton}
        <button type="button" class="add-server" aria-label="New server" onclick={() => wizard.open()}>
          <Icon name="plus" size={26} />
        </button>
      {:else}
        <ServiceCard card={item} />
      {/if}
    </div>
  {/each}
</div>

<style>
  .cards {
    position: relative;
    display: grid;
    align-content: start;
    grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
    gap: 12px;
  }
  .place {
    display: grid;
    min-width: 0;
  }
  /* The page opens one by one (.enter in web/style.css) */
  :global(.enter) .place > :global(*) {
    animation-delay: var(--delay);
  }
  .add-server {
    min-height: 82px;
    display: grid;
    place-items: center;
    color: var(--dim);
    border: 2px dashed var(--line);
    border-radius: 14px;
    transition:
      color 0.15s,
      border-color 0.15s,
      transform 0.14s;
  }
  .add-server:hover {
    color: var(--accent);
    border-color: var(--accent);
  }
  .add-server:active {
    transform: scale(0.98);
  }

  /* Phones */
  @media (max-width: 760px) {
    .cards {
      grid-template-columns: minmax(0, 1fr);
      gap: 9px;
    }
    /* The menu at the bottom has New. It is only here when there is nothing else. */
    .place:has(.add-server):not(:only-child) {
      display: none;
    }
  }
</style>
