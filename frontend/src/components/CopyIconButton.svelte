<!-- A square button that copies a text. The icon rolls to a check mark. -->
<script>
  import { copyText } from "../lib/copy.js";
  import Icon from "./Icon.svelte";

  let { text, label, title = text, what = "Address" } = $props();
</script>

<button
  type="button"
  class="btn square"
  {title}
  aria-label={label}
  onclick={(event) => copyText(text, event.currentTarget, what)}
>
  <span class="rolling"><span><Icon name="copy" /></span><span><Icon name="check" /></span></span>
</button>

<style>
  .rolling > span {
    display: grid;
    place-items: center;
  }
</style>
