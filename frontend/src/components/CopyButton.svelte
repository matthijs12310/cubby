<!-- A button that copies a text. The text on it rolls to "Copied". -->
<script>
  import { oldPage } from "../lib/old-page.js";
  import Icon from "./Icon.svelte";

  let { text, label = text, what = "Address", small = false } = $props();
</script>

<button
  type="button"
  class={["btn cp", { sm: small }]}
  title="Copy"
  onclick={(event) => oldPage.copy(text, event.currentTarget, what)}
>
  <span class="ro cut"><span class={{ "m cut": label === text }}>{label}</span><span>Copied</span></span>
  <Icon name="copy" size={16} />
</button>
