<!-- In the bubble: the color themes. -->
<script>
  import { theme, THEMES } from "../lib/theme.svelte.js";

  let { close } = $props();
</script>

<div class="themes">
  {#each THEMES as { id, name }}
    <button type="button" aria-pressed={id === theme.id} onclick={() => close(id)}>
      <span class="theme-color" data-theme={id || "cubby"}></span>{name}
    </button>
  {/each}
</div>
