<!-- Text that fades in when it changes. Only another number in it does not count as a change. -->
<script>
  import { fadeIn } from "../lib/motion.svelte.js";
  import { withoutNumbers } from "../lib/text.js";

  let { text, ...attributes } = $props();
</script>

{#key withoutNumbers(text)}
  <span in:fadeIn {...attributes}>{text}</span>
{/key}
