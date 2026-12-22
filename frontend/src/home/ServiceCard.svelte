<!-- One card on Home. What it shows is made in cards.js. -->
<script>
  import CopyIconButton from "../components/CopyIconButton.svelte";
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import { fadeIn, openSideways } from "../lib/motion.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { startServer, stopServer } from "../lib/servers.svelte.js";
  import { startWindows, stopWindows } from "../lib/windows.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";
  import FlipFigures from "./FlipFigures.svelte";

  let { card } = $props();

  const isWindows = $derived(!card.server);
  const continueDraft = () => wizard.open(card.server);

  function open(event) {
    if (!card.draft) return; // the link opens the page
    event.preventDefault();
    continueDraft();
  }

  /** The state in the card is of now, and not what this tab remembered. */
  const isReal = $derived(isWindows ? data.isWindowsReal : data.areServersReal);

  const message = new Message();
  const run = (work) => work.catch((error) => message.error(error.message));
  const start = () => run(isWindows ? startWindows() : startServer(card.key));
  const stop = () => run(isWindows ? stopWindows() : stopServer(card.key));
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

  <div class="f act" inert={!isReal}>
    {#if card.draft}
      <button type="button" class="btn primary" disabled={card.deleting} onclick={continueDraft}>
        <Icon name="gear" size={16} />Continue
      </button>
    {:else}
      <PowerButton id={card.key} {...card.power} onstart={start} onstop={stop} />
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
