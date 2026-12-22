<!-- In the bubble: for which game is the new address? -->
<script>
  import Icon from "../components/Icon.svelte";
  import { ADDRESS_KINDS } from "../lib/playit.svelte.js";

  let { close } = $props();
</script>

<div class="column kinds">
  {#each ADDRESS_KINDS as { id, name, icon }}
    <button type="button" class="choice" onclick={() => close(id)}><Icon name={icon} />{name}</button>
  {/each}
</div>

<style>
  .kinds {
    gap: 8px;
    min-width: 200px;
  }
</style>
