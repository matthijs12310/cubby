<!-- After an update: it worked (goes away by itself), or it did not. -->
<script>
  import { closeProblem, openSetupPage, startUpdate, update } from "../lib/update.svelte.js";
  import { fadeAway, riseIn } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";

  const SHOW_MS = 6000;

  $effect(() => {
    if (!update.justInstalled) return;
    const timer = setTimeout(close, SHOW_MS);
    return () => clearTimeout(timer);
  });
  const close = () => (update.justInstalled = "");
</script>

{#snippet closeButton(onclick)}
  <button type="button" class="btn square compact" title="Close" aria-label="Close" {onclick}
    ><Icon name="x" size={16} /></button
  >
{/snippet}

{#if update.problem}
  <div class="done bad" role="alert" in:riseIn={0} out:fadeAway>
    <span class="sign"><Icon name="alert" size={20} /></span>
    <span class="words"><b>The update did not work</b><span class="dim">{update.problem}</span></span>
    <button type="button" class="btn compact" onclick={openSetupPage}>Setup page</button>
    <button type="button" class="btn compact" onclick={startUpdate}>Try again</button>
    {@render closeButton(closeProblem)}
  </div>
{:else if update.justInstalled}
  <div class="done" role="status" in:riseIn={0} out:fadeAway>
    <span class="sign"><Icon name="check" size={18} /></span>
    <span class="words"
      ><b>Update done</b><span class="dim">You have Cubby {update.justInstalled} now</span></span
    >
    {@render closeButton(close)}
  </div>
{/if}

<style>
  .done {
    position: fixed;
    z-index: 40;
    right: 0;
    bottom: calc(24px + env(safe-area-inset-bottom));
    left: 0;
    display: flex;
    align-items: center;
    gap: 13px;
    flex-wrap: wrap;
    justify-content: flex-end;
    width: max-content;
    max-width: calc(100vw - 24px);
    margin: 0 auto;
    padding: 11px 12px 11px 14px;
    background: var(--card);
    border: 1px solid var(--accent);
    border-radius: 14px;
    box-shadow: 0 10px 34px rgb(0 0 0 / 0.45);
  }
  .done.bad {
    border-color: var(--stop);
  }
  .bad .sign {
    color: var(--stop);
    background: none;
  }
  .sign {
    flex: none;
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    color: var(--accent);
    background: var(--soft);
    border-radius: 10px;
  }
  .words {
    flex: 1;
    display: grid;
    min-width: 0;
    padding-right: 10px;
  }
  @media (max-width: 760px) {
    .bad .words {
      flex-basis: calc(100% - 60px);
    }
    .done {
      bottom: calc(86px + env(safe-area-inset-bottom));
    }
  }
</style>
