<!-- The first letter of a player, in a color. One who just joined pops in. -->
<script>
  import { popIn } from "../lib/motion.svelte.js";

  let { name } = $props();
  const color = $derived((name.charCodeAt(0) * 3 + name.charCodeAt(1)) % 4 || 0);
</script>

<span class="face face-{color}" title={name} in:popIn>{name[0].toUpperCase()}</span>
