<!-- A square button that copies a text. The icon rolls to a check mark. -->
<script>
  import { oldPage } from "../lib/old-page.js";
  import Icon from "./Icon.svelte";

  let { text, label } = $props();
</script>

<button
  type="button"
  class="btn sq"
  title={text}
  aria-label={label}
  onclick={(event) => oldPage.copy(text, event.currentTarget, "Address")}
>
  <span class="ro"><span><Icon name="copy" /></span><span><Icon name="check" /></span></span>
</button>

<style>
  .ro > span {
    display: grid;
    place-items: center;
  }
</style>
