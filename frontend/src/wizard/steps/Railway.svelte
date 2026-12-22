<!-- Join to start: a small listener on Railway waits for players. You paste commands to put it there.
     When Railway has a one-button setup, this step can work like playit.gg. -->
<script>
  import CopyButton from "../../components/CopyButton.svelte";
  import Pane from "../../components/Pane.svelte";
  import { makeRailwayCode } from "../accounts.js";
  import Path from "./Path.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const RAILWAY = "npx -y @railway/cli";
  const setupCommands = (code) =>
    [
      `${RAILWAY} init --name cubby`,
      `${RAILWAY} add --service minecraft --variables "GATE_URL=${location.origin}/api/gate/${code}"`,
      `${RAILWAY} up --service minecraft`,
      `${RAILWAY} tcp-proxy create --port 25565 --service minecraft`,
    ].join("\n");
</script>

{#snippet command(shown, text)}
  <code>{shown}</code><CopyButton {text} label="Copy" what="Command" small />
{/snippet}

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
    <div class="col">
      <ol class="steps">
        <li>
          In the <span class="m">railway</span> folder of this project, log in (free):
          {@render command(`${RAILWAY} login`, `${RAILWAY} login`)}
        </li>
        <li>
          Run these one by one: {@render command(setupCommands("…"), setupCommands(form.draft.gate_token))}
        </li>
        <li>
          On <a class="lnk" href="https://railway.com/dashboard" target="_blank" rel="noopener">Railway</a>,
          turn on Settings, Deploy, Serverless. Not needed on the Free plan.
        </li>
        <li>Paste the address from the last command:</li>
      </ol>
      <input
        class="in"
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
        <button type="button" class="btn sm" onclick={() => makeRailwayCode(form)}>Try again</button>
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
