<!-- Everything about an update of Cubby, in one place of the menu: the button, how far it is, that it worked, or why it
     did not. Phones have no menu: they see it on Home (home/HomeUpdate.svelte). -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import { openDown } from "../lib/motion.svelte.js";
  import { closeProblem, openSetupPage, startUpdate, update } from "../lib/update.svelte.js";
</script>

{#if update.problem}
  <div class="problem" role="alert" transition:openDown>
    <span class="line">
      <Icon name="alert" /><b>Update did not work</b>
      <button type="button" class="close" title="Close" aria-label="Close" onclick={closeProblem}
        ><Icon name="x" size={15} /></button
      >
    </span>
    <p class="dim small">{update.problem}</p>
    <button type="button" class="btn compact" onclick={startUpdate}>Try again</button>
    <button type="button" class="btn compact" onclick={openSetupPage}>Setup page</button>
  </div>
{:else if update.justInstalled}
  <div class="it update done" role="status" transition:openDown>
    <Icon name="check" /><span>Updated to {update.justInstalled}</span>
  </div>
{:else if update.newest || update.work}
  <button type="button" class="it update" disabled={!!update.work} onclick={startUpdate} transition:openDown>
    {#if update.work}
      <cube-draw key="update" to={update.work.part}></cube-draw><FadingText text={update.work.text} />
    {:else}
      <Icon name="save" /><span>Update to {update.newest}</span>
    {/if}
  </button>
{/if}

<style>
  .it {
    color: var(--accent);
  }
  .done {
    pointer-events: none;
  }
  .problem {
    flex: none;
    display: grid;
    gap: 8px;
    padding: 10px;
    background: var(--card);
    border: 1px solid color-mix(in srgb, var(--stop) 60%, var(--card));
    border-radius: 11px;
  }
  .line {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: 14px;
  }
  .line > :global(.icon) {
    color: var(--stop);
  }
  b {
    flex: 1;
  }
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .close {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    color: var(--dim);
    border-radius: 8px;
  }
  .close:hover {
    color: var(--ink);
    background: var(--field);
  }
</style>
