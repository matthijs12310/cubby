<!-- Shows one of several things, like the steps of the wizard. Another one comes in from the side, and the height
     goes along. -->
<script>
  import { slideFrom, smoothSize } from "../lib/motion.svelte.js";

  let {
    /** The place in the order. A higher number comes in from the right, a lower one from the left. */
    position,
    /** Something else that changes the height. */
    watch = undefined,
    children,
    ...attributes
  } = $props();

  let element;
  smoothSize(
    () => element,
    "height",
    () => [position, watch],
  );

  let previous;
  const side = $derived.by(() => {
    const from = previous === undefined || position > previous ? 1 : -1;
    previous = position;
    return from;
  });
</script>

<div bind:this={element} {...attributes}>
  {#key position}
    <div in:slideFrom={side}>{@render children()}</div>
  {/key}
</div>
