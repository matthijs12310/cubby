<!-- A button that copies a text. The text on it rolls to "Copied". -->
<script>
  import { copyText } from "../lib/copy.js";
  import Icon from "./Icon.svelte";

  let { text, label = text, what = "Address", small = false, class: className = "" } = $props();
</script>

<button
  type="button"
  class={["btn cp", className, { sm: small }]}
  title="Copy"
  onclick={(event) => copyText(text, event.currentTarget, what)}
>
  <span class="ro cut"><span class={{ "m cut": label === text }}>{label}</span><span>Copied</span></span>
  <Icon name="copy" size={16} />
</button>
