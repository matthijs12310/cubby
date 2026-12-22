<!-- A part that you can open and close. It opens smoothly. -->
<script>
  import { openDown } from "../lib/motion.svelte.js";

  let { title, isOpen = $bindable(false), children } = $props();
  let isClosing = $state(false);

  function toggle(event) {
    event.preventDefault(); // the browser would close it at once
    isClosing = isOpen;
    isOpen = !isOpen;
  }
</script>

<details open={isOpen || isClosing} class={{ closing: isClosing }}>
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <summary onclick={toggle}>{title}</summary>
  {#if isOpen}
    <div transition:openDown onoutroend={() => (isClosing = false)}>{@render children()}</div>
  {/if}
</details>
