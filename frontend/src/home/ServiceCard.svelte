<!-- One card on Home. What it shows is made in cards.js. -->
<script>
  import CopyAddress from "../components/CopyAddress.svelte";
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import { fadeIn, openSideways } from "../lib/motion.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { isTerraria } from "../lib/minecraft.js";
  import { Message } from "../lib/message.svelte.js";
  import { startServer, stopServer } from "../lib/servers.svelte.js";
  import { iconOf, startDesktop, stopDesktop } from "../lib/desktops.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";
  import FlipFigures from "./FlipFigures.svelte";

  let { card } = $props();

  const { desktop } = $derived(card);
  const continueDraft = () => wizard.open(card.server);

  function open(event) {
    if (!card.draft) return; // the link opens the page
    event.preventDefault();
    continueDraft();
  }

  /** The state in the card is of now, and not what this tab remembered. */
  const isReal = $derived(desktop ? data.areDesktopsReal : data.areServersReal);

  const message = new Message();
  const run = (work) => work.catch((error) => message.error(error.message));
  const start = () => run(desktop ? startDesktop(desktop.id) : startServer(card.key));
  const stop = () => run(desktop ? stopDesktop(desktop.id) : stopServer(card.key));
</script>

<article class={["card", { deleting: card.deleting }]} inert={card.deleting}>
  <a class="top" href={card.link} onclick={open}>
    <span class="tile {card.color}">
      {#if desktop}<Icon name={iconOf(desktop)} size={22} />{:else}<ServerIcon
          server={card.server}
          size={22}
        />{/if}
    </span>
    <span class="grow">
      <b class="one-line">{card.name}</b>
      <span class="dim row status">
        {#key card.color}<i class="dot {card.color}" in:fadeIn></i>{/key}
        <FadingText class="one-line" title={card.status} text={card.status} />
      </span>
    </span>
    <span class="dim">{card.price}</span>
  </a>

  <a class="figures" href={card.link} onclick={open} tabindex="-1">
    <FlipFigures off={card.figuresOff} on={card.figuresOn} />
  </a>

  <div class="row actions" inert={!isReal}>
    {#if card.draft}
      <button type="button" class="btn primary" disabled={card.deleting} onclick={continueDraft}>
        <Icon name="gear" size={16} />Continue
      </button>
    {:else}
      <PowerButton id={card.key} {...card.power} onstart={start} onstop={stop} />
      {#if desktop}
        <a class="btn square" href={card.link} title="Open" aria-label="Open"><Icon name="full" /></a>
      {:else if !card.deleting}
        {#if card.address}
          <span class="copy" transition:openSideways
            ><CopyAddress address={card.address} hasTwoFields={isTerraria(card.server)} /></span
          >
        {/if}
        <a class="btn square" href="{card.link}/settings" title="Settings" aria-label="Settings"
          ><Icon name="gear" /></a
        >
      {/if}
    {/if}
  </div>
  <MessageLine message={message.current} />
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
  .actions :global(.btn) {
    flex: 1;
  }
  .actions :global(.square) {
    flex: none;
  }
  .copy {
    flex: none;
  }
  .deleting .figures,
  .deleting .actions {
    opacity: 0.45;
  }
</style>
