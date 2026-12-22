<!-- A button that copies a text. The text on it rolls to "Copied". -->
<script>
  import { copyText } from "../lib/copy.js";
  import Icon from "./Icon.svelte";

  let { text, label = text, what = "Address", small = false, class: className = "" } = $props();
</script>

<button
  type="button"
  class={["btn copy-button", className, { compact: small }]}
  title="Copy"
  onclick={(event) => copyText(text, event.currentTarget, what)}
>
  <span class="rolling one-line"
    ><span class={{ "mono one-line": label === text }}>{label}</span><span>Copied</span></span
  >
  <Icon name="copy" size={16} />
</button>
