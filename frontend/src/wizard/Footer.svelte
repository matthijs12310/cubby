<!-- The bottom of the wizard: the price, and the buttons of this step. -->
<script>
  import MessageLine from "../components/MessageLine.svelte";
  import Icon from "../components/Icon.svelte";
  import Spinner from "../components/Spinner.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import { openDown, smoothSize } from "../lib/motion.svelte.js";
  import { priceText } from "../lib/text.js";
  import { data } from "../lib/data.svelte.js";
  import { connectPlayit } from "./accounts.js";
  import { wizard } from "./wizard.svelte.js";

  let { form } = $props();

  const { step } = $derived(form);
  const isUploading = $derived(form.progress?.text.startsWith("Uploading"));
  const canSkip = $derived(!form.before && !form.isForSettings);

  // In the settings: a new Minekube address only works after a restart.
  const needsRestart = $derived.by(() => {
    if (!form.isForSettings || step !== "minekube") return false;
    const { state } = form.draft;
    return state?.status === "running" && state.minekube !== form.minekubeName;
  });

  const canPickAnother = $derived(
    (step === "playit" && !form.isPlayitConnected && !form.isBedrock) || step === "railway",
  );
  const hasNext = $derived(
    step === "address" ||
      step === "minekube" ||
      step === "extras" ||
      step === "customSize" ||
      (step === "joins" && !!form.riskyVersions) ||
      (step === "playit" && form.isPlayitConnected) ||
      step === "railway" ||
      (step === "world" && form.world === "import" && !!form.worldFile),
  );
  const hasSkip = $derived(
    canSkip && !["service", "summary", "customSize"].includes(step) && !canPickAnother,
  );
  const isEmpty = $derived(
    step !== "playit" && !canPickAnother && !hasNext && !hasSkip && step !== "summary",
  );

  let progressBox = $state();
  smoothSize(
    () => progressBox,
    "width",
    () => form.progress?.text,
  );
</script>

{#snippet price()}
  <span class="big">{form.cost ? priceText(form.cost) : ""}</span> <span class="dim">while on</span>
{/snippet}

{#if !isEmpty}
  <div class="row foot" transition:openDown>
    <div class="grow">
      {#if form.isBusy}
        {#if isUploading}<span class="dim">Keep this page open</span>{/if}
      {:else if step === "summary"}
        {@render price()}
        {#if !form.isDesktop && !form.isTerraria}
          <br />
          <a class="dim small" href="https://aka.ms/MinecraftEULA" target="_blank" rel="noopener"
            >You accept the Minecraft EULA</a
          >
        {/if}
      {:else if step === "customSize"}
        {@render price()}
      {:else if canPickAnother}
        <button
          type="button"
          class="btn"
          onclick={() => form.goTo(step === "railway" ? "starter" : "address", -1)}
        >
          Pick another
        </button>
      {:else if hasSkip}
        <button type="button" class="btn" onclick={() => wizard.skipToSummary()}
          ><Icon name="skip" size={16} />Skip the rest</button
        >
      {/if}
    </div>

    {#if form.isBusy}
      <div bind:this={progressBox}>
        <PowerButton
          id="make"
          power="starting"
          label={form.progress.text}
          progress={form.progress.part}
          showLabel
        />
      </div>
    {:else if step === "summary"}
      {#if form.draft}
        <button type="button" class="btn danger" onclick={(event) => wizard.deleteDraft(event.currentTarget)}
          >Delete</button
        >
      {/if}
      <button type="button" class="btn primary" disabled={!form.isComplete} onclick={() => wizard.create()}>
        <Icon name="plus" size={16} />Create
      </button>
    {:else if needsRestart}
      <button type="button" class="btn" onclick={() => wizard.next()}>Later</button>
      <button type="button" class="btn primary" onclick={(event) => wizard.restartNow(event.currentTarget)}>
        <Icon name="undo" size={16} />Restart now
      </button>
    {:else if hasNext}
      <button
        type="button"
        class="btn primary"
        disabled={form.isChecking || (step === "railway" && !form.isRailwayConnected)}
        onclick={() => wizard.next()}
      >
        {#if form.isChecking}<Spinner />{/if}{form.isForSettings && !wizard.hasMoreForAddress
          ? "Done"
          : "Next"}
      </button>
    {:else if step === "playit" && !data.hasPlayit && !form.draft?.playit_secret_set && form.playit.step !== "waiting"}
      <button type="button" class="btn primary" onclick={() => connectPlayit(form)}
        ><Icon name="full" size={16} />Open playit.gg</button
      >
    {/if}
  </div>
{/if}
<MessageLine message={form.errorAt("footer")} />

<style>
  .foot {
    flex-wrap: wrap;
    min-height: 58px;
    padding-top: 16px;
  }
</style>
