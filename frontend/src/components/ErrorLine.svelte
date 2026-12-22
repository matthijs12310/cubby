<!-- An error under the thing it is about. The space for it opens and closes. The same error again shakes. -->
<script>
  import { openDown, shake } from "../lib/motion.svelte.js";

  /** {text}, or null for nothing. */
  let { error } = $props();
</script>

{#if error}
  <div class="ln bad" role="alert" transition:openDown>
    {#key error}<span in:shake>{error.text}</span>{/key}
  </div>
{/if}
