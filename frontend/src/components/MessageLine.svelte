<!-- A message under the thing it is about. The space for it opens and closes. The same message again shakes. -->
<script>
  import { openDown, shake } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";

  /** `message` is {text, isError}, or null for nothing. */
  let { message } = $props();
</script>

{#if message}
  <div
    class={["message", { bad: message.isError }]}
    role={message.isError ? "alert" : "status"}
    transition:openDown
  >
    {#if !message.isError}<Icon name="check" size={16} />{/if}
    {#key message}<span in:shake>{message.text}</span>{/key}
  </div>
{/if}
