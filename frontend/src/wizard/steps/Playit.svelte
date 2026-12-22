<!-- Connect playit.gg: what you need to do, then wait until you approve it, then the address. -->
<script>
  import CopyButton from "../../components/CopyButton.svelte";
  import Icon from "../../components/Icon.svelte";
  import Pane from "../../components/Pane.svelte";
  import Setting from "../../components/Setting.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import Switch from "../../components/Switch.svelte";
  import { canAddBedrock } from "../../lib/minecraft.js";
  import { connectPlayit, disconnectPlayit, playitAction, switchBedrock } from "../accounts.js";
  import Path from "../../components/Path.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const { step, problem, url } = $derived(form.playit);
  const stage = $derived.by(() => {
    if (step === "waiting") return "approve";
    if (!form.draft?.playit_secret_set) return "start";
    if (step === "ready" || (!step && form.isPlayitConnected)) return "ready";
    if (step === "problem" || step === "bad_key") return "problem";
    return "making";
  });
  const position = $derived(["start", "approve", "making", "ready", "problem"].indexOf(stage));

  const bedrockAddress = $derived((form.draft?.playit_bedrock_address || "").split(":")[0]);

  const about = $derived.by(() => {
    if (stage === "start") return "It gives your server an address that never changes";
    if (form.isPlayitConnected) return "Players always use this address";
    return stage === "approve" ? "This page goes on by itself" : "";
  });
</script>

{#snippet problemText()}
  {#if problem}<p class="warn small">{problem}</p>{/if}
{/snippet}
{#snippet disconnectButton()}
  <button type="button" class="btn compact" onclick={(event) => disconnectPlayit(form, event.currentTarget)}
    >Disconnect</button
  >
{/snippet}

<Title text={form.isPlayitConnected && stage !== "start" ? "Connected" : "Connect playit.gg"} {about} />
{#if stage === "start"}
  <div class="centered">{@render problemText()}</div>
{/if}

<Pane {position} watch={[problem, form.playit.bedrock_step, form.bedrock]} role="status">
  {#if stage === "start"}
    <Path
      steps={[
        ["Make a free account", "About 2 minutes, one time"],
        ["Press Approve", "So Cubby can use it"],
        ["Come back here", "The address is made for you"],
      ]}
    />
  {:else}
    <div class="stage">
      {#if stage === "approve"}
        <cube-load></cube-load>
        <b>Approve it on playit.gg</b>
        <div class="row">
          <a class="btn compact" href={url} target="_blank" rel="noopener"
            ><Icon name="full" size={16} />Open again</a
          >
          <button type="button" class="btn compact" onclick={() => playitAction(form, "cancel")}
            >Cancel</button
          >
        </div>
      {:else if stage === "making"}
        <cube-load></cube-load>
        <b>Making your address</b>
        {@render problemText()}
        {@render disconnectButton()}
      {:else if stage === "ready"}
        <span class="tick"><Icon name="check" size={38} /></span>
        <CopyButton text={form.playit.address || form.draft.playit_address} />
        {#if form.isBedrock}<span class="dim small">Port 19132</span>{/if}
        {@render problemText()}
        {#if canAddBedrock(form)}
          <div class="bedrock">
            <Setting icon="phone" name="Bedrock players too">
              <Switch isOn={form.bedrock} onchange={(isOn) => switchBedrock(form, isOn)} />
            </Setting>
            {#if form.bedrock && form.playit.bedrock_problem}
              <p class="warn small">{form.playit.bedrock_problem}</p>
              {#if !bedrockAddress}
                <button type="button" class="btn compact" onclick={() => switchBedrock(form, true)}
                  >Try again</button
                >
              {/if}
            {/if}
            {#if form.bedrock && bedrockAddress}
              <CopyButton text={bedrockAddress} />
              <span class="dim small">Port 19132</span>
            {:else if form.bedrock && form.playit.bedrock_step === "pending"}
              <Spinner />
            {/if}
          </div>
        {/if}
        {@render disconnectButton()}
      {:else}
        {@render problemText()}
        {#if step === "problem" && !form.isBedrock}
          <p class="dim small">
            Or add a {form.isTerraria ? "Terraria" : "Minecraft Java"} tunnel with local port 25565 to this agent
            on playit.gg.
          </p>
        {/if}
        <div class="row">
          {#if step === "problem"}
            <button type="button" class="btn compact primary" onclick={() => connectPlayit(form)}
              >Try again</button
            >
          {/if}
          {@render disconnectButton()}
        </div>
      {/if}
    </div>
  {/if}
</Pane>

<style>
  .centered {
    text-align: center;
  }
  .centered:empty {
    display: none;
  }
  .stage {
    display: grid;
    justify-items: center;
    gap: 12px;
    padding: 6px 0;
    text-align: center;
  }
  .bedrock {
    display: grid;
    justify-items: center;
    gap: 10px;
    width: min(320px, 100%);
  }
  .bedrock :global(.setting) {
    width: 100%;
  }
  .stage .row {
    flex-wrap: wrap;
    justify-content: center;
  }
</style>
