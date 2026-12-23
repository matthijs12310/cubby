<!-- Some settings only work after a restart. This says which ones, on every tab. It takes its own room at the bottom, so
     it never lies on the log or on what you type. -->
<script module>
  /** Server id -> the changes that you pressed Later for. */
  const later = $state({});
</script>

<script>
  import FloatingCard from "../components/FloatingCard.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { openDown } from "../lib/motion.svelte.js";
  import { isRunning, restartServer } from "../lib/servers.svelte.js";
  import { askRestart } from "../lib/ask-power.js";
  import { restartNames } from "./restart-names.js";

  let {
    server,
    message,
    /** In the settings it always shows. */
    isInSettings,
  } = $props();

  const changes = $derived(restartNames(server.state.changed));
  const isShown = $derived(
    isRunning(server) && !!server.state.stale && (isInSettings || later[server.id] !== changes),
  );

  async function restart(button) {
    if (!(await askRestart(server, button))) return false;
    restartServer(server.id).catch((error) => message.error(error.message));
    return false; // the button is gone now
  }
</script>

{#if isShown}
  <div class="restart" transition:openDown>
    <FloatingCard kind="warn" icon="restart" title="Restart to use your changes" text={changes}>
      {#if !isInSettings}
        <button type="button" class="btn compact" onclick={() => (later[server.id] = changes)}>Later</button>
      {/if}
      <WorkButton class="primary compact" {message} onclick={restart}>Restart</WorkButton>
    </FloatingCard>
  </div>
{/if}

<style>
  .restart {
    position: sticky;
    bottom: 0;
    z-index: 4;
    flex: none;
    margin-top: auto;
    pointer-events: none;
  }
  .restart > :global(*) {
    pointer-events: auto;
  }
</style>
