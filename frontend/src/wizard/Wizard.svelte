<!-- The window for a new server: one question at a time. Everything else gets a good default. -->
<script>
  import Icon from "../components/Icon.svelte";
  import Pane from "../components/Pane.svelte";
  import { fadeAway, shrinkAway } from "../lib/motion.svelte.js";
  import { versionsOf } from "../lib/versions.svelte.js";
  import { followPlayit, isPlayitFinished } from "./accounts.js";
  import Footer from "./Footer.svelte";
  import Address from "./steps/Address.svelte";
  import DesktopSize from "./steps/DesktopSize.svelte";
  import DesktopSummary from "./steps/DesktopSummary.svelte";
  import Extras from "./steps/Extras.svelte";
  import KeepFiles from "./steps/KeepFiles.svelte";
  import Distro from "./steps/Distro.svelte";
  import Look from "./steps/Look.svelte";
  import CustomSize from "./steps/CustomSize.svelte";
  import Joins from "./steps/Joins.svelte";
  import Kind from "./steps/Kind.svelte";
  import Minekube from "./steps/Minekube.svelte";
  import Playit from "./steps/Playit.svelte";
  import Railway from "./steps/Railway.svelte";
  import Service from "./steps/Service.svelte";
  import Size from "./steps/Size.svelte";
  import Starter from "./steps/Starter.svelte";
  import Summary from "./steps/Summary.svelte";
  import Version from "./steps/Version.svelte";
  import WorldMode from "./steps/WorldMode.svelte";
  import WorldSize from "./steps/WorldSize.svelte";
  import World from "./steps/World.svelte";
  import { wizard } from "./wizard.svelte.js";

  const STEPS = {
    service: Service,
    kind: Kind,
    version: Version,
    joins: Joins,
    size: Size,
    customSize: CustomSize,
    world: World,
    worldSize: WorldSize,
    worldMode: WorldMode,
    address: Address,
    playit: Playit,
    minekube: Minekube,
    starter: Starter,
    railway: Railway,
    summary: Summary,
  };
  const DESKTOP_STEPS = {
    distro: Distro,
    extras: Extras,
    keepFiles: KeepFiles,
    look: Look,
    desktopSize: DesktopSize,
    summary: DesktopSummary,
  };

  const form = $derived(wizard.form);
  const Step = $derived((form.isDesktop ? DESKTOP_STEPS : STEPS)[form.step]);
  const stepNumber = $derived(form.steps.indexOf(form.step));
  const canGoBack = $derived.by(() => {
    if (form.isForSettings) return form.step !== "address" && !form.isBedrock;
    return !!form.before || stepNumber > (form.draft ? 1 : 0); // a draft is a server already
  });

  // What changes the height of a step while you are in it.
  const height = $derived([
    form.isDesktop || versionsOf(form.kind),
    versionsOf(form.kind)?.isComplete,
    form.playit,
    form.draft,
    form.worldFile,
    form.bedrock,
    form.riskyVersions,
  ]);

  const isWaitingForPlayit = $derived(
    wizard.isOpen &&
      form.address === "playit" &&
      !!form.draft &&
      !(form.isForSettings && form.step === "address") &&
      !isPlayitFinished(form),
  );
  $effect(() => {
    if (isWaitingForPlayit) return followPlayit(form);
  });

  // A new step: the reader and the keyboard start at its title. The name can be typed at once, but not on a phone:
  // there the keyboard would pop up.
  let formElement = $state();
  $effect(() => {
    if (!formElement) return;
    form.position;
    const hasMouse = matchMedia("(hover: hover)").matches;
    const start = form.step === "summary" && hasMouse ? "[name=name]" : ".title, .service";
    formElement.querySelector(start)?.focus({ preventScroll: true });
  });

  function onkeydown(event) {
    if (event.key === "Enter" && event.target.type === "text")
      formElement.querySelector(".foot .primary:not(:disabled)")?.click();
  }
</script>

<svelte:window onkeydown={(event) => event.key === "Escape" && wizard.close()} />

{#if wizard.isOpen}
  <!-- A press next to the window closes it. The choices are still there the next time. -->
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    class="veil"
    id="wizardVeil"
    out:fadeAway
    onoutroend={() => wizard.gone()}
    onmousedown={(event) => event.target === event.currentTarget && wizard.close()}
  >
    <div class="dlg" role="dialog" aria-modal="true" aria-label="New server" out:shrinkAway>
      <!-- svelte-ignore a11y_no_noninteractive_element_interactions (Enter and Escape work in the whole window) -->
      <form
        id="wizard"
        autocomplete="off"
        bind:this={formElement}
        onsubmit={(event) => event.preventDefault()}
        {onkeydown}
      >
        <div class="row top">
          {#if canGoBack}
            <button
              type="button"
              class="btn square"
              aria-label="Back"
              disabled={form.isBusy}
              onclick={() => wizard.back()}
            >
              <i class="arrow back"></i>
            </button>
          {:else}
            <span class="tile on">
              <Icon
                name={form.isForSettings ? "link" : form.step === "service" ? "plus" : "cube"}
                size={22}
              />
            </span>
          {/if}
          {#if form.isForSettings || form.step === "service"}
            <h1 class="grow">{form.isForSettings ? "Join address" : "New server"}</h1>
          {:else}
            <div class="bar grow">
              <i style:transform="scaleX({(stepNumber + 1) / form.steps.length})"></i>
            </div>
          {/if}
          <button type="button" class="btn square" aria-label="Close" onclick={() => wizard.close()}
            ><Icon name="x" /></button
          >
        </div>

        <Pane class="flow" position={form.position} watch={height}>
          <fieldset disabled={form.isBusy}><Step {form} /></fieldset>
        </Pane>

        <Footer {form} />
      </form>
    </div>
  </div>
{/if}

<style>
  .veil {
    position: fixed;
    inset: 0;
    z-index: 20;
    display: grid;
    place-items: center;
    padding: 16px;
    background: var(--veil);
    animation: fade 0.25s;
  }
  .dlg {
    display: flex;
    flex-direction: column;
    gap: 18px;
    width: min(660px, 100%);
    max-height: 100%;
    padding: 20px;
    overflow: hidden auto;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 18px;
    animation: grow 0.25s cubic-bezier(0.2, 0.9, 0.2, 1);
  }
  .top {
    gap: 14px;
    min-height: 42px;
    margin-bottom: 14px;
  }
  .top .bar {
    height: 4px;
    background: var(--line);
  }
  h1 {
    margin: 0;
  }
  form :global(.flow) {
    min-height: 330px;
  }
  fieldset {
    display: flex;
    flex-direction: column;
    gap: 11px;
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }
  /* The choice that is picked */
  form :global(.flow [aria-pressed="true"]) {
    background: var(--soft);
    border-color: var(--accent);
  }

  /* The guide stays in sight next to the window */
  @media (min-width: 761px) {
    .veil {
      transition: right 0.34s var(--ease);
    }
    :global(.helping) .veil {
      right: 340px;
    }
  }

  /* Phones */
  @media (max-width: 760px) {
    .veil {
      padding: 10px;
    }
    .dlg {
      padding: 16px;
    }
  }
  @media (max-width: 560px) {
    form :global(.flow) {
      min-height: 300px;
    }
  }
</style>
