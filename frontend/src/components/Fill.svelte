<!-- A bar behind a row or a button. It fills up slowly to `part` (0 to 1). -->
<script>
  import { fillTo } from "../lib/motion.svelte.js";

  let { part, isDone = false } = $props();
</script>

<u class={["fill", { end: isDone }]}><i {@attach fillTo(part)}></i></u>

<style>
  i {
    transform: scaleX(0);
  }
</style>
