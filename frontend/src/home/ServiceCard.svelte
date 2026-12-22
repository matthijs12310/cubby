<!-- One card on Home. What it shows is made in cards.js. -->
<script>
  import CopyIconButton from "../components/CopyIconButton.svelte";
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import { fadeIn, openSideways } from "../lib/motion.svelte.js";
  import { oldPage } from "../lib/old-page.js";
  import FlipFigures from "./FlipFigures.svelte";

  let { card } = $props();

  const isWindows = $derived(!card.server);
  const continueDraft = () => oldPage.openWizard(card.server);

  function open(event) {
    if (!card.draft) return; // the link opens the page
    event.preventDefault();
    continueDraft();
  }

  // An error shows under this row. The button itself is gone by then.
  let buttons = $state();

  function press(action, button) {
    if (isWindows) oldPage.windowsAction(action, button);
    else oldPage.serverAction(action, card.key, buttons);
  }
</script>

<article class={["card", { deleting: card.deleting }]} inert={card.deleting}>
  <a class="top" href={card.link} onclick={open}>
    <span class="ki {card.color}">
      {#if isWindows}<Icon name="monitor" size={22} />{:else}<ServerIcon
          server={card.server}
          size={22}
        />{/if}
    </span>
    <span class="g">
      <b class="cut">{card.name}</b>
      <span class="dim f st">
        {#key card.color}<i class="dot {card.color}" in:fadeIn></i>{/key}
        <FadingText class="cut" title={card.status} text={card.status} />
      </span>
    </span>
    <span class="dim">{card.price}</span>
  </a>

  <a class="figures" href={card.link} onclick={open} tabindex="-1">
    <FlipFigures off={card.figuresOff} on={card.figuresOn} />
  </a>

  <div class="f act" bind:this={buttons}>
    {#if card.draft}
      <button type="button" class="btn primary" disabled={card.deleting} onclick={continueDraft}>
        <Icon name="gear" size={16} />Continue
      </button>
    {:else}
      <PowerButton
        id={card.key}
        {...card.power}
        onstart={(button) => press("start", button)}
        onstop={(button) => press("stop", button)}
      />
      {#if isWindows}
        <a class="btn sq" href="#windows" title="Open" aria-label="Open"><Icon name="full" /></a>
      {:else if !card.deleting}
        {#if card.address}
          <span class="copy" transition:openSideways
            ><CopyIconButton text={card.address} label="Copy the address" /></span
          >
        {/if}
        <a class="btn sq" href="{card.link}/settings" title="Settings" aria-label="Settings"
          ><Icon name="gear" /></a
        >
      {/if}
    {/if}
  </div>
  {#if card.deleting}<u class="sweep"></u>{/if}
</article>

<style>
  .card {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 14px;
    min-width: 0;
  }
  .top {
    display: flex;
    align-items: center;
    gap: 13px;
    width: 100%;
  }
  .top b {
    display: block;
    font-size: 17px;
  }
  .act :global(.btn) {
    flex: 1;
  }
  .act :global(.sq) {
    flex: none;
  }
  .copy {
    flex: none;
  }
  .deleting .figures,
  .deleting .act {
    opacity: 0.45;
  }
</style>
