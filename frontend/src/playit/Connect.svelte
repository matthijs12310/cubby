<!-- Connect playit.gg: approve it there, and then an API key. Or the small place for a second connection. -->
<script>
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Pane from "../components/Pane.svelte";
  import Path from "../components/Path.svelte";
  import ApiKey from "./ApiKey.svelte";
  import { connect, playit, stopConnecting } from "../lib/playit.svelte.js";

  let { isFirst } = $props();

  const { step, url, problem } = $derived(playit.claim);
</script>

<div class={["connect", { first: isFirst }]}>
  <Pane position={playit.needsKey ? 2 : step === "waiting" ? 1 : 0} watch={problem} role="status">
    {#if playit.needsKey}
      <div class="stage">
        <b class="big">Now the API key</b>
        <span class="dim">With it, Cubby can also delete agents that you don't need</span>
        <ApiKey />
        <button type="button" class="btn compact" onclick={() => (playit.needsKey = false)}>Skip</button>
      </div>
    {:else if step === "waiting"}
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
      <div class={["stage", { small: !isFirst }]}>
        {#if isFirst}
          <b class="big">Connect playit.gg</b>
          <span class="dim">Addresses that never change, for all your servers</span>
          <Path
            steps={[
              ["Make a free account", "About 2 minutes, one time"],
              ["Press Approve", "So Cubby can use it"],
              ["Create an API key", "That page opens by itself"],
              ["Come back with its secret", "Then Cubby can delete old agents too"],
            ]}
          />
        {:else}
          <span class="dim plug"><Icon name="plug" size={30} /></span>
          <span class="words">
            <b>One more connection</b>
            <span class="dim">Then two servers can be on together</span>
          </span>
        {/if}
        <div class="problem">
          <MessageLine message={problem ? { text: problem, isError: true } : null} />
        </div>
        <button type="button" class={["btn", { primary: isFirst }]} onclick={() => connect()}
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
  .words {
    display: grid;
    gap: 10px;
  }
  .problem:empty {
    display: none;
  }
  /* Phones: one line, with the button at the end */
  @media (max-width: 760px) {
    .connect:not(.first) {
      min-height: 0;
      padding: 14px;
    }
    .small {
      grid-template-columns: auto minmax(0, 1fr) auto;
      align-items: center;
      gap: 12px;
      text-align: left;
    }
    .small .words {
      gap: 2px;
      font-size: 14px;
    }
    .small > .btn {
      margin: 0;
      padding: 0 12px;
    }
    .small .problem {
      grid-row: 2;
      grid-column: 1 / -1;
    }
  }
</style>
