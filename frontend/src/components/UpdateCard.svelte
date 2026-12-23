<!-- After an update: it worked (goes away by itself), or it did not. -->
<script>
  import { closeProblem, openSetupPage, startUpdate, update } from "../lib/update.svelte.js";
  import { fadeAway, riseIn } from "../lib/motion.svelte.js";
  import FloatingCard from "./FloatingCard.svelte";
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
  <div class="place" in:riseIn={0} out:fadeAway>
    <FloatingCard kind="bad" icon="alert" title="The update did not work" text={update.problem}>
      <button type="button" class="btn compact" onclick={openSetupPage}>Setup page</button>
      <button type="button" class="btn compact" onclick={startUpdate}>Try again</button>
      {@render closeButton(closeProblem)}
    </FloatingCard>
  </div>
{:else if update.justInstalled}
  <div class="place" in:riseIn={0} out:fadeAway>
    <FloatingCard icon="check" title="Update done" text="You have Cubby {update.justInstalled} now">
      {@render closeButton(close)}
    </FloatingCard>
  </div>
{/if}

<style>
  .place {
    position: fixed;
    z-index: 40;
    right: 12px;
    bottom: calc(24px + env(safe-area-inset-bottom));
    left: 12px;
    pointer-events: none;
  }
  .place > :global(*) {
    pointer-events: auto;
  }
  @media (max-width: 760px) {
    .place {
      bottom: calc(86px + env(safe-area-inset-bottom));
    }
  }
</style>
