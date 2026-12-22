<!-- Join to start: a small listener on Railway waits for players. You paste commands to put it there.
     When Railway has a one-button setup, this step can work like playit.gg. -->
<script>
  import Pane from "../../components/Pane.svelte";
  import RailwaySteps from "../../components/RailwaySteps.svelte";
  import { makeRailwayCode } from "../accounts.js";
  import Path from "./Path.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

<Title text="Connect Railway" about="It waits for players while the server is off" />
<Pane position={form.isRailwayOpened ? 1 : 0} watch={[form.draft, form.railwayError]}>
  {#if !form.isRailwayOpened}
    <Path
      steps={[
        ["Make a free account", "On railway.com"],
        ["Paste two things in a terminal", "Cubby gives them to you"],
        ["Copy the address back", "Players join that address"],
      ]}
    />
  {:else if form.draft?.gate_token}
    <div class="column">
      <RailwaySteps code={form.draft.gate_token} />
      <input
        class="field"
        type="text"
        name="gate"
        placeholder="name.proxy.rlwy.net:12345"
        aria-label="Address from Railway"
        spellcheck="false"
        bind:value={form.railwayAddress}
        oninput={() => form.save()}
      />
    </div>
  {:else}
    <div class="waiting">
      {#if form.railwayError}
        <p class="warn">{form.railwayError}</p>
        <button type="button" class="btn compact" onclick={() => makeRailwayCode(form)}>Try again</button>
      {:else}
        <cube-load></cube-load>
      {/if}
    </div>
  {/if}
</Pane>

<style>
  .waiting {
    display: grid;
    justify-items: center;
    gap: 12px;
    padding: 6px 0;
    text-align: center;
  }
</style>
