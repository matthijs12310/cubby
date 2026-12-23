<!-- A card with settings. On a phone only its title shows, with what is picked now. A press opens it. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import { fadeIn, openDown } from "../../lib/motion.svelte.js";
  import { screen } from "../../lib/screen.svelte.js";

  let {
    icon,
    title,
    /** What is picked now, in one or two words. */
    note = "",
    /** On a phone it is open at first. */
    startsOpen = false,
    /** On a computer the card has no title. */
    onlyPhoneTitle = false,
    children,
  } = $props();

  // svelte-ignore state_referenced_locally
  let isOpen = $state(startsOpen);
</script>

<div class="card column">
  {#if screen.isPhone}
    <button type="button" class="title" aria-expanded={isOpen} onclick={() => (isOpen = !isOpen)}>
      <Icon name={icon} /><b class="grow">{title}</b>
      {#if note && !isOpen}<span class="dim one-line" in:fadeIn>{note}</span>{/if}
      <i class="arrow"></i>
    </button>
  {:else if !onlyPhoneTitle}
    <h2><Icon name={icon} />{title}</h2>
  {/if}
  {#if !screen.isPhone || isOpen}
    <div class="column" transition:openDown>{@render children()}</div>
  {/if}
</div>

<style>
  .title {
    display: flex;
    align-items: center;
    gap: 10px;
    width: calc(100% + 32px);
    min-height: 56px;
    margin: -16px;
    padding: 0 18px 0 16px;
    font-size: 16px;
    text-align: left;
  }
  .title > :global(.icon) {
    color: var(--dim);
  }
  .title + .column {
    padding-top: 16px;
  }
  .title > .arrow {
    transform: translateY(-2px) rotate(45deg);
    transition: transform 0.3s var(--ease);
  }
  .title[aria-expanded="true"] > .arrow {
    transform: translateY(2px) rotate(-135deg);
  }
</style>
