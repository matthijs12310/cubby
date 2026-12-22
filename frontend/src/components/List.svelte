<!-- A list where things come in, go away and move to their new place. The height goes along. -->
<script>
  import { growIn, placesIn, riseIn, smoothSize } from "../lib/motion.svelte.js";

  let {
    items,
    /** Gives a name for each item that stays the same. */
    keyOf = (item) => item.id,
    /** Draws one item. */
    item,
    /** Shows when there is nothing. */
    empty = "",
    gap = 2,
  } = $props();

  let list = $state();
  const places = placesIn(() => list);
  let hadItems = false;

  $effect.pre(() => {
    items;
    places.remember();
  });
  smoothSize(
    () => list,
    "height",
    () => items,
  );
  $effect(() => {
    hadItems = items.length > 0;
  });

  /** The first ones rise up one by one. A new one between the others grows. */
  const comeIn = (node, index) => (hadItems ? growIn(node) : riseIn(node, index));
</script>

<ul class="list" style:gap="{gap}px" bind:this={list}>
  {#each items as entry, index (keyOf(entry))}
    <li in:comeIn={index} out:places.leave animate:places.move>{@render item(entry)}</li>
  {/each}
  {#if empty && !items.length}<li class="dim empty">{empty}</li>{/if}
</ul>

<style>
  .list {
    position: relative;
  }
  .empty {
    display: flex;
    align-items: center;
    min-height: 46px;
  }
</style>
