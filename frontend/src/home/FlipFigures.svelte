<!-- Three figures. They roll over to three other ones when the service goes on or off. -->
<script>
  import { fadeIn } from "../lib/motion.svelte.js";

  let { off, on } = $props();

  // The last figures stay to look at while they roll away.
  let lastOn = null;
  const shownOn = $derived((lastOn = on || lastOn) || off);
</script>

{#snippet figures(list)}
  {#each list as { value, label, part }}
    <div class="figure">
      {#key value === "-"}<b class="one-line" in:fadeIn>{value}</b>{/key}
      <span class="dim small">{label}</span>
      {#if part != null}
        <div class="bar"><i style:transform="scaleX({Math.min(1, part)})"></i></div>
      {/if}
    </div>
  {/each}
{/snippet}

<span class={["window", { "is-on": on }]}>
  <span class="layer when-off">{@render figures(off)}</span>
  <span class="layer when-on">{@render figures(shownOn)}</span>
</span>

<style>
  .window {
    position: relative;
    display: block;
    height: 92px;
    overflow: hidden;
  }
  .layer {
    position: absolute;
    inset: 0;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    transition:
      transform 0.42s var(--ease),
      opacity 0.42s var(--ease);
  }
  .when-on {
    transform: translateY(105%);
    opacity: 0;
  }
  .is-on .when-on {
    transform: none;
    opacity: 1;
  }
  .is-on .when-off {
    transform: translateY(-105%);
    opacity: 0;
  }
  .figure {
    padding: 10px 12px;
    background: var(--field);
    border-radius: 10px;
  }
  .figure b {
    display: block;
    font-size: 19px;
  }
  .bar {
    margin-top: 7px;
    background: var(--line);
  }
</style>
