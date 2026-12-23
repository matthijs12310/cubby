<!-- Start, Stop, or the cube that draws itself while it starts. While it stops, the lines go away again. -->
<script>
  import { fadeIn } from "../lib/motion.svelte.js";
  import FadingText from "./FadingText.svelte";
  import Icon from "./Icon.svelte";

  let {
    /** Of the service. The cube goes on from where another cube with the same id was. */
    id,
    /** "off", "on", "starting" or "stopping" */
    power,
    /** What it is doing now, for when you hover over it. */
    label = "",
    /** Also show the label next to the cube. */
    showLabel = false,
    /** 0 to 1 */
    progress = 0,
    /** Only the icon, in a quiet square. */
    isSmall = false,
    onstart,
    onstop,
  } = $props();

  const isMoving = $derived(power === "starting" || power === "stopping");

  // The cube never goes back during one start or stop.
  let farthest = 0;
  let farthestOf = "";
  const done = $derived.by(() => {
    if (farthestOf !== power) farthest = 0;
    farthestOf = power;
    farthest = Math.max(0.03, farthest, Math.min(1, progress || 0));
    return farthest;
  });

  $effect.pre(() => {
    if (!isMoving) window.cubeForget(id);
  });
</script>

{#if power === "off"}
  <button
    type="button"
    class={["btn", isSmall ? "square start" : "primary"]}
    title={isSmall ? "Start" : undefined}
    aria-label="Start"
    in:fadeIn
    onclick={(event) => onstart(event.currentTarget)}
  >
    <Icon name="play" size={isSmall ? 20 : 16} />{#if !isSmall}Start{/if}
  </button>
{:else if power === "on"}
  <button
    type="button"
    class={["btn danger", { square: isSmall }]}
    title={isSmall ? "Stop" : undefined}
    aria-label="Stop"
    in:fadeIn
    onclick={(event) => onstop(event.currentTarget)}
  >
    <Icon name="stop" size={isSmall ? 20 : 16} />{#if !isSmall}Stop{/if}
  </button>
{:else}
  <button
    type="button"
    class={["btn filling-button draw", { off: power === "stopping", square: isSmall }]}
    disabled
    title={label}
    aria-label={label}
    in:fadeIn
  >
    {#key power}
      <cube-draw key="{id}:{power === 'stopping'}" to={power === "stopping" ? 1 - done : done}></cube-draw>
    {/key}
    {#if showLabel}<FadingText text={label} />{/if}
  </button>
{/if}

<style>
  .start {
    color: var(--accent);
  }
  .square.filling-button {
    min-width: 0;
  }
</style>
