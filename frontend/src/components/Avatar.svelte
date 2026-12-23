<!-- The face of a player. Until it is there, or without a skin: the first letter in a color. One who just joined pops in. -->
<script>
  import { faceOf, knownFace } from "../lib/faces.js";
  import { isBedrock, isTerraria } from "../lib/minecraft.js";
  import { popIn } from "../lib/motion.svelte.js";

  let { name, server } = $props();

  const color = $derived((name.charCodeAt(0) * 3 + name.charCodeAt(1)) % 4 || 0);
  const letter = $derived(name.replace(/^\./, "")[0]?.toUpperCase());
  const hasSkin = $derived(!isTerraria(server) && !isBedrock(server));

  let face = $state("");
  let isNew = $state(false);
  $effect.pre(() => {
    const asked = name;
    face = hasSkin ? knownFace(asked) : "";
    isNew = !face;
    if (hasSkin && !face) faceOf(asked).then((found) => asked === name && (face = found));
  });
</script>

<span class="face face-{color}" title={name} in:popIn>
  <span>{letter}</span>
  {#if face}<img src={face} alt="" class={{ new: isNew }} />{/if}
</span>

<style>
  .face > * {
    grid-area: 1 / 1;
  }
  img {
    width: 100%;
    height: 100%;
    border-radius: inherit;
  }
  .new {
    animation: come 0.35s;
  }
  @keyframes come {
    from {
      opacity: 0;
    }
  }
</style>
