<!-- Start, Stop, or the cube that draws itself while it starts. While it stops, the lines go away again. -->
<script>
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
  <button type="button" class="btn primary" onclick={(event) => onstart(event.currentTarget)}>
    <Icon name="play" size={16} />Start
  </button>
{:else if power === "on"}
  <button type="button" class="btn danger" onclick={(event) => onstop(event.currentTarget)}>
    <Icon name="stop" size={16} />Stop
  </button>
{:else}
  <button
    type="button"
    class={["btn filling-button draw", { off: power === "stopping" }]}
    disabled
    title={label}
    aria-label={label}
  >
    {#key power}
      <cube-draw key="{id}:{power === 'stopping'}" to={power === "stopping" ? 1 - done : done}></cube-draw>
    {/key}
    {#if showLabel}<FadingText text={label} />{/if}
  </button>
{/if}
