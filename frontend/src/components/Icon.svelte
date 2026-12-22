<!-- A line icon. The drawings are in icons.js. -->
<script>
  import { ICONS } from "./icons.js";

  let { name, size = 18 } = $props();
</script>

<svg class="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">{@html ICONS[name]}</svg>
