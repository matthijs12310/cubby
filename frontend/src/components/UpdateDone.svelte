<!-- After an update that you started here: it worked. Goes away by itself. -->
<script>
  import { update } from "../lib/update.svelte.js";
  import { riseIn, fadeAway } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";

  const SHOW_MS = 6000;

  $effect(() => {
    if (!update.justInstalled) return;
    const timer = setTimeout(close, SHOW_MS);
    return () => clearTimeout(timer);
  });
  const close = () => (update.justInstalled = "");
</script>

{#if update.justInstalled}
  <div class="done" role="status" in:riseIn={0} out:fadeAway>
    <span class="sign"><Icon name="check" size={18} /></span>
    <span class="words"
      ><b>Update done</b><span class="dim">You have Cubby {update.justInstalled} now</span></span
    >
    <button type="button" class="btn square compact" title="Close" aria-label="Close" onclick={close}
      ><Icon name="x" size={16} /></button
    >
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
    width: max-content;
    max-width: calc(100vw - 24px);
    margin: 0 auto;
    padding: 11px 12px 11px 14px;
    background: var(--card);
    border: 1px solid var(--accent);
    border-radius: 14px;
    box-shadow: 0 10px 34px rgb(0 0 0 / 0.45);
  }
  .sign {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    color: var(--accent);
    background: var(--soft);
    border-radius: 10px;
  }
  .words {
    display: grid;
    padding-right: 10px;
  }
  @media (max-width: 760px) {
    .done {
      bottom: calc(86px + env(safe-area-inset-bottom));
    }
  }
</style>
