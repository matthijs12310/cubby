<!-- Opens your passkeys. -->
<script>
  import { openBubble } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { loadPasskeys } from "../lib/passkeys.js";
  import MessageLine from "./MessageLine.svelte";
  import Security from "./Security.svelte";

  let { children, ...attributes } = $props();
  const message = new Message();

  async function show({ currentTarget }) {
    try {
      openBubble(currentTarget, Security, { passkeys: await loadPasskeys() });
    } catch (error) {
      message.error(error.message);
    }
  }
</script>

<button type="button" onclick={show} {...attributes}>{@render children()}</button>
<MessageLine message={message.current} />
