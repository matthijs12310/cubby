<!-- The place for a connection that is not there yet: connect playit.gg, or a second time. -->
<script>
  import Icon from "../components/Icon.svelte";
  import Pane from "../components/Pane.svelte";
  import Path from "../components/Path.svelte";
  import { connect, playit, stopConnecting } from "../lib/playit.svelte.js";

  let { isFirst } = $props();

  const { step, url, problem } = $derived(playit.claim);
</script>

<div class={["connect", { first: isFirst }]}>
  <Pane position={step === "waiting" ? 1 : 0} watch={problem} role="status">
    {#if step === "waiting"}
      <div class="stage">
        <cube-load></cube-load>
        <b>Approve it on playit.gg</b>
        <div class="row">
          <a class="btn compact" href={url} target="_blank" rel="noopener"
            ><Icon name="full" size={16} />Open again</a
          >
          <button type="button" class="btn compact" onclick={stopConnecting}>Cancel</button>
        </div>
      </div>
    {:else}
      <div class="stage">
        {#if isFirst}
          <b class="big">Connect playit.gg</b>
          <span class="dim">Addresses that never change, for all your servers</span>
          <Path
            steps={[
              ["Make a free account", "About 2 minutes, one time"],
              ["Press Approve", "So Cubby can use it"],
              ["Come back here", "Then you make addresses"],
            ]}
          />
        {:else}
          <span class="dim"><Icon name="plug" size={30} /></span>
          <b>One more connection</b>
          <span class="dim">Then two servers can be on together</span>
        {/if}
        {#if problem}<p class="warn small">{problem}</p>{/if}
        <button type="button" class={["btn", { primary: isFirst }]} onclick={connect}
          ><Icon name="full" size={16} />{isFirst ? "Open playit.gg" : "Connect"}</button
        >
      </div>
    {/if}
  </Pane>
</div>

<style>
  .connect {
    display: grid;
    align-content: center;
    min-height: 220px;
    padding: 20px;
    border: 1.5px dashed var(--line);
    border-radius: 18px;
  }
  .first {
    border: 0;
  }
  .stage {
    display: grid;
    justify-items: center;
    gap: 10px;
    text-align: center;
  }
  .stage > .btn,
  .stage > .row {
    margin-top: 8px;
  }
  .stage :global(.path) {
    text-align: left;
  }
</style>
