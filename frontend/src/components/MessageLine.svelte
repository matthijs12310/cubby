<!-- The answer to what you did, under the thing it is about. The space for it opens and closes. The same message again
     shakes. It looks like a small Notice. -->
<script>
  import { openDown, shake } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";

  /** `message` is {text, isError}, or null for nothing. */
  let { message } = $props();
</script>

{#if message}
  <div
    class={["message notice", message.isError ? "bad" : "good"]}
    role={message.isError ? "alert" : "status"}
    transition:openDown
  >
    <Icon name={message.isError ? "alert" : "check"} size={17} />
    {#key message}<span in:shake>{message.text}</span>{/key}
  </div>
{/if}
