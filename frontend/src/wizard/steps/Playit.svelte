<!-- The address of playit.gg. The first time you connect it: what you need to do, then wait until you approve it. -->
<script>
  import { untrack } from "svelte";
  import AddressParts from "../../components/AddressParts.svelte";
  import CopyButton from "../../components/CopyButton.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Pane from "../../components/Pane.svelte";
  import Setting from "../../components/Setting.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import Switch from "../../components/Switch.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { openAgain } from "../../lib/other-tab.js";
  import { canAddBedrock } from "../../lib/minecraft.js";
  import { connectPlayit, playitAction, switchBedrock } from "../accounts.js";
  import Path from "../../components/Path.svelte";
  import { wizard } from "../wizard.svelte.js";
  import Title from "./Title.svelte";

  let { form } = $props();

  const { step, problem, url } = $derived(form.playit);
  const stage = $derived.by(() => {
    if (step === "waiting") return "approve";
    if (!form.draft?.playit_secret_set) return data.hasPlayit && !problem ? "making" : "start";
    if (step === "ready" || (!step && form.isPlayitConnected)) return "ready";
    if (step === "problem" || step === "bad_key") return "problem";
    return "making";
  });
  const position = $derived(["start", "approve", "making", "ready", "problem"].indexOf(stage));

  // playit.gg is connected already: this server gets an address at once.
  $effect(() => {
    if (stage === "making" && !step && !form.draft?.playit_secret_set)
      untrack(() => playitAction(form, "connect"));
  });

  const bedrockAddress = $derived((form.draft?.playit_bedrock_address || "").split(":")[0]);

  const about = $derived.by(() => {
    if (stage === "start") return "It gives your server an address that never changes";
    if (form.isPlayitConnected) return "Players always use this address";
    return stage === "approve" ? "This page goes on by itself" : "";
  });
</script>

{#snippet problemText()}
  <MessageLine message={problem ? { text: problem, isError: true } : null} />
{/snippet}
{#snippet addressesButton()}
  <button type="button" class="btn compact" onclick={() => wizard.openAddresses()}
    ><Icon name="link" size={16} />All addresses</button
  >
{/snippet}

<Title
  text={form.isPlayitConnected && stage !== "start"
    ? "Connected"
    : stage === "start" || stage === "approve"
      ? "Connect playit.gg"
      : "Your address"}
  {about}
/>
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
          <a
            class="btn compact"
            href={url}
            target="_blank"
            rel="noopener"
            onclick={(event) => openAgain(event, url)}><Icon name="full" size={16} />Open again</a
          >
          <button type="button" class="btn compact" onclick={() => playitAction(form, "cancel")}
            >Cancel</button
          >
        </div>
      {:else if stage === "making"}
        <cube-load></cube-load>
        <b>Making your address</b>
        {@render problemText()}
      {:else if stage === "ready"}
        <span class="tick"><Icon name="check" size={38} /></span>
        {#if form.isTerraria}<AddressParts address={form.playit.address || form.draft.playit_address} />
        {:else}<CopyButton text={form.playit.address || form.draft.playit_address} />{/if}
        {#if form.isBedrock}<span class="dim small">Port 19132</span>{/if}
        {@render problemText()}
        {#if canAddBedrock(form)}
          <div class="bedrock">
            <Setting icon="phone" name="Bedrock players too">
              <Switch isOn={form.bedrock} onchange={(isOn) => switchBedrock(form, isOn)} />
            </Setting>
            {#if form.bedrock && form.playit.bedrock_problem}
              <MessageLine message={{ text: form.playit.bedrock_problem, isError: true }} />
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
        {@render addressesButton()}
      {:else}
        {@render problemText()}
        <div class="row">
          {#if step === "problem"}
            <button type="button" class="btn compact primary" onclick={() => connectPlayit(form)}
              >Try again</button
            >
          {/if}
          {@render addressesButton()}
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
