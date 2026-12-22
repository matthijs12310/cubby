<!-- The question mark: opens the guides at the side (help/Help.svelte). -->
<script>
  import { help } from "../help/help.svelte.js";
</script>

<button
  type="button"
  class="btn square help-button"
  aria-expanded={help.isOpen}
  aria-controls="help"
  title="Help"
  aria-label="Help"
  onclick={(event) => help.toggle(event.currentTarget)}>?</button
>
