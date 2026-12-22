<!-- Opens the color themes. -->
<script>
  import { openBubble } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { changeTheme } from "../lib/theme.svelte.js";
  import MessageLine from "./MessageLine.svelte";
  import ThemePicker from "./ThemePicker.svelte";

  let { children, ...attributes } = $props();
  const message = new Message();

  async function pick(event) {
    const id = await openBubble(event.currentTarget, ThemePicker);
    if (id !== undefined) changeTheme(id).catch((error) => message.error(error.message));
  }
</script>

<button type="button" onclick={pick} {...attributes}>{@render children()}</button>
<MessageLine message={message.current} />
