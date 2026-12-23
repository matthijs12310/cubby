<!-- One card on Home: the name, how it is, and one button to start or stop. The rest is on its own page. What it shows
     is made in cards.js. -->
<script>
  import CopyAddress from "../components/CopyAddress.svelte";
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import { askStop, askStopDesktop } from "../lib/ask-power.js";
  import { fadeIn, openSideways } from "../lib/motion.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { isTerraria } from "../lib/minecraft.js";
  import { Message } from "../lib/message.svelte.js";
  import { startServer, stopServer } from "../lib/servers.svelte.js";
  import { iconOf, startDesktop, stopDesktop } from "../lib/desktops.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";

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
  async function stop(button) {
    const isSure = await (desktop ? askStopDesktop(desktop, button) : askStop(card.server, button));
    if (isSure) run(desktop ? stopDesktop(desktop.id) : stopServer(card.key));
  }
</script>

<article class={["card", card.color, { deleting: card.deleting }]} inert={card.deleting}>
  <a class="top" href={card.link} onclick={open}>
    <span class="tile {card.color}">
      {#if desktop}<Icon name={iconOf(desktop)} size={22} />{:else}<ServerIcon
          server={card.server}
          size={22}
        />{/if}
    </span>
    <span class="grow">
      <b class={{ long: card.name.length > 24 }} title={card.name}>{card.name}</b>
      <span class="dim status">
        {#key card.color}<i class="dot {card.color}" in:fadeIn></i>{/key}
        <FadingText class="text" title={card.status} text={card.status} />
      </span>
    </span>
  </a>

  <div class="row actions" inert={!isReal}>
    {#if card.draft}
      <button type="button" class="btn" disabled={card.deleting} onclick={continueDraft}>Continue</button>
    {:else}
      {#if card.address}
        <span transition:openSideways
          ><CopyAddress address={card.address} hasTwoFields={isTerraria(card.server)} /></span
        >
      {/if}
      <PowerButton id={card.key} {...card.power} isSmall onstart={start} onstop={stop} />
    {/if}
  </div>
  <div class="under"><MessageLine message={message.current} /></div>
  {#if card.deleting}<u class="sweep"></u>{/if}
</article>

<style>
  .card {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-content: center;
    align-items: center;
    column-gap: 10px;
    padding: 0 16px 0 0;
    transition: border-color 0.3s;
  }
  .card:hover {
    border-color: var(--dim);
  }
  /* What is on stands out from the rest */
  .card.on {
    border-color: color-mix(in srgb, var(--running) 45%, var(--line));
  }
  .card.on:hover {
    border-color: var(--running);
  }
  .top {
    display: flex;
    align-items: center;
    gap: 13px;
    min-height: 82px;
    padding: 14px 0 14px 16px;
  }
  /* The whole name shows: a long one is smaller, on two lines */
  b {
    display: -webkit-box;
    overflow: hidden;
    font-size: 16px;
    font-weight: 650;
    line-height: 1.25;
    overflow-wrap: anywhere;
    text-wrap: balance;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }
  .long {
    font-size: 14.5px;
  }
  .status {
    display: flex;
    gap: 7px;
    margin-top: 3px;
    font-size: 14px;
  }
  .dot {
    margin-top: 5px;
  }
  .status :global(.text) {
    display: -webkit-box;
    overflow: hidden;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }
  .bad .status {
    color: var(--stop);
  }
  .under {
    grid-column: 1 / -1;
    padding-left: 16px;
  }
  .under :global(.message) {
    margin-bottom: 14px;
  }
  .deleting .actions {
    opacity: 0.45;
  }
  @media (max-width: 760px) {
    .card {
      padding-right: 12px;
    }
    .top {
      min-height: 70px;
      padding: 11px 0 11px 12px;
    }
    .under {
      padding-left: 12px;
    }
  }
</style>
