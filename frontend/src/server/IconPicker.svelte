<!-- In the bubble: the icons for a server. -->
<script>
  import Icon from "../components/Icon.svelte";

  let { picked, close } = $props();
</script>

<div class="icons">
  {#each window.serverIcons as name}
    <button
      type="button"
      class="tile"
      aria-label={name || "cube"}
      aria-pressed={name === picked}
      onclick={() => close(name)}>{@html window.serverIcon(name, 22)}</button
    >
  {/each}
  <button
    type="button"
    class="tile"
    title="Your own picture"
    aria-label="Your own picture"
    aria-pressed={picked.startsWith("own:")}
    onclick={() => close("own")}><Icon name="folder" size={20} /></button
  >
</div>

<style>
  .icons {
    display: grid;
    grid-template-columns: repeat(5, 44px);
    justify-content: center;
    gap: 7px;
  }
  .tile {
    width: 44px;
    height: 44px;
  }
  [aria-pressed="true"] {
    color: var(--accent);
    background: var(--soft);
  }
</style>
