<!-- The top of the page: icon, name, state, Start or Stop, and the address. -->
<script>
  import CopyButton from "../components/CopyButton.svelte";
  import FadingText from "../components/FadingText.svelte";
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import IconButton from "../components/IconButton.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import { askRestart, askStop } from "../lib/ask-power.js";
  import { ask } from "../lib/bubble.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { bedrockNow, isTerraria, joinNow, steamLink } from "../lib/minecraft.js";
  import { openDown, openSideways, smoothSize } from "../lib/motion.svelte.js";
  import { linkTo, open } from "../lib/page.svelte.js";
  import { isOff, serverPower } from "../lib/power.js";
  import { isRunning, restartServer, startServer, stopServer } from "../lib/servers.svelte.js";
  import { screen } from "../lib/screen.svelte.js";
  import { SERVER_STATUS, statusColor } from "../lib/text.js";
  import { pickIcon } from "./icon.js";
  import { playitProgress } from "./playit-progress.js";

  let {
    server,
    /** A Message, for errors. */
    message,
    /** It is off, and all of this is big in the middle of the page. */
    isAsleep = false,
  } = $props();

  const live = $derived(server.state);
  const color = $derived(statusColor(live.status));
  const power = $derived(serverPower(live));
  const statusText = $derived.by(() => {
    if (data.problem) return "No connection";
    const isMoving = !isRunning(server) && !isOff(live.status);
    return (isMoving && live.step) || SERVER_STATUS[live.status] || live.status;
  });

  const connecting = $derived(playitProgress(server));
  // The next time the cube starts empty.
  $effect(() => {
    if (!connecting) window.cubeForget(`${server.id}:playit`);
  });
  const { address } = $derived(joinNow(server));
  const bedrock = $derived(bedrockNow(server));
  /** On a phone two addresses are a line of their own, under the name. */
  const openAddress = (node) =>
    screen.isPhone && node.matches(".both") ? openDown(node) : openSideways(node);

  const run = (work) => work.catch((error) => message.error(error.message));

  /** The small button next to the cube. While it starts it can still stop as usual. */
  const endNow = $derived.by(() => {
    if (["on", "off"].includes(power.power)) return null;
    const isTooEarlyOrLate = ["stopping", "preparing", "restarting"].includes(live.status);
    if (isTooEarlyOrLate) return { label: "Force stop", press: forceStop };
    return { label: "Stop", press: () => run(stopServer(server.id)) };
  });

  async function forceStop(event) {
    const button = event.currentTarget;
    if (await ask(button, "Force stop?", "The last minutes are not saved.", "Force stop", "Wait"))
      run(stopServer(server.id, { force: true }));
  }

  async function stop(button) {
    if (await askStop(server, button)) run(stopServer(server.id));
  }

  async function restart(event) {
    if (await askRestart(server, event.currentTarget)) run(restartServer(server.id));
  }

  // The name gets wider with another state, and Start is next to it.
  let who = $state();
  smoothSize(
    () => who,
    "width",
    () => statusText,
  );
  let buttons = $state();
  smoothSize(
    () => buttons,
    "width",
    () => [power.power, endNow?.label],
  );
</script>

<header
  class={["head", { "has-address": address && !bedrock, asleep: isAsleep }]}
  style:--letters={server.name.length}
>
  <button
    type="button"
    class="btn square back"
    title="Home"
    aria-label="Home"
    onclick={() => open(linkTo.home())}
  >
    <i class="arrow"></i>
  </button>
  <IconButton
    {server}
    class="server-icon {color}"
    data-part="icon"
    inert={!data.areServersReal}
    onclick={(event) => pickIcon(server, event.currentTarget, message)}
  />
  <div class="who" data-part="who" bind:this={who}>
    <h1 class={["one-line", { long: server.name.length > 20 }]} title={server.name}>{server.name}</h1>
    <i class="dot phone-dot {color}"></i>
    <span class="row dim status"
      ><i class="dot {color}"></i><FadingText class="one-line" text={statusText} /></span
    >
  </div>
  <div class="row actions" data-part="act" bind:this={buttons} inert={!data.areServersReal}>
    <PowerButton id={server.id} {...power} onstart={() => run(startServer(server.id))} onstop={stop} />
    {#if power.power === "on"}
      <button type="button" class="btn square" title="Restart" aria-label="Restart" onclick={restart}
        ><Icon name="restart" size={17} /></button
      >
    {/if}
    {#if endNow}
      <button
        type="button"
        class="btn square danger"
        title={endNow.label}
        aria-label={endNow.label}
        onclick={endNow.press}><Icon name="x" size={16} /></button
      >
    {/if}
  </div>
  {#if connecting}
    <div class="join" data-part="join" transition:openSideways>
      <button type="button" class="btn filling-button draw" disabled>
        <cube-draw key="{server.id}:playit:false" to={connecting.part}></cube-draw><FadingText
          text={connecting.text}
        />
      </button>
    </div>
  {:else if address}
    <div class={["join", { row: isTerraria(server), both: bedrock }]} data-part="join" transition:openAddress>
      {#if isTerraria(server)}
        <!-- Terraria asks for the address and the port in two fields. -->
        {@const [host, port = "7777"] = address.split(":")}
        <a
          class="btn steam"
          href={steamLink(server, address)}
          title="Close Terraria first, then Steam opens it"
        >
          <Icon name="play" size={16} />Join
        </a>
        <CopyButton text={host} />
        <CopyButton text={port} what="Port" />
      {:else if bedrock}
        <span class="dim">Java</span><CopyButton text={address} />
        <span class="dim" title="Port 19132">Bedrock</span><CopyButton text={bedrock} />
      {:else}
        <CopyButton text={address} />
      {/if}
    </div>
  {/if}
  {#if isAsleep}
    <button type="button" class="btn last-log" onclick={() => open(linkTo.server(server.id, "logs", "last"))}>
      <Icon name="log" size={16} />Last log
    </button>
  {/if}
  <HelpButton />
</header>

<style>
  .back,
  .phone-dot {
    display: none;
  }
  .join .filling-button {
    max-width: 100%;
  }
  .join .steam {
    flex: none;
  }
  .join.both {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 3px 9px;
    margin: -8px 0; /* the header stays as high as with one address */
    font-size: 13px;
  }
  .head:has(.both) .actions {
    flex: none; /* in a narrow window the name and the addresses get shorter */
  }
  .both :global(.btn) {
    justify-content: space-between;
    height: 27px;
    padding: 0 9px;
    font-size: 12.5px;
    border-radius: 8px;
  }
  .join i {
    transform: scaleX(0);
    transition-duration: 3s;
  }

  /* Off: big, in the middle */
  .head.asleep {
    position: relative;
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 14px;
    min-height: 420px;
    padding-bottom: 7dvh;
    container-type: inline-size;
  }
  .head.asleep > :global(*) {
    position: relative;
  }
  .head.asleep > :global(.server-icon) {
    display: grid;
    width: 112px;
    height: 112px;
    border-radius: 27px;
    color: var(--accent);
    background: var(--soft);
  }
  .head.asleep > :global(.server-icon > :first-child:not(.own)) {
    width: 58px;
    height: 58px;
    animation: float 3.6s ease-in-out infinite alternate;
  }
  .head.asleep > :global(.server-icon .pencil) {
    right: 0;
    bottom: 0;
    width: 28px;
    height: 28px;
  }
  .head.asleep .who {
    display: flex;
    flex: none;
    flex-direction: column;
    align-items: center;
    gap: 8px;
    max-width: 100%;
    margin: 6px 0 8px;
  }
  /* As big as fits on one line */
  .head.asleep h1 {
    max-width: 100%;
    padding-bottom: 0.08em;
    font-size: clamp(26px, calc(100cqw / (var(--letters) * 0.66)), 72px);
    line-height: 1.1;
    letter-spacing: -0.03em;
    text-align: center;
    text-wrap: balance;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  .head.asleep .status {
    height: auto;
    font-size: 17px;
    opacity: 1;
  }
  .head.asleep .status .dot {
    display: block;
  }
  .head.asleep .actions :global(.btn) {
    width: auto;
    min-width: 176px;
    height: 58px;
    gap: 10px;
    padding: 0 28px;
    font-size: 19px;
    border-radius: 15px;
  }
  /* It goes away: the name flies here */
  .head.asleep .join[inert] {
    display: none;
  }
  .head.asleep .last-log {
    color: var(--dim);
  }
  .head.asleep > :global(.help-button) {
    position: absolute;
    top: var(--help-top, -56px); /* next to the tabs */
    right: 0;
  }
  @keyframes float {
    from {
      transform: translateY(3px);
    }
    to {
      transform: translateY(-4px);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .head.asleep > :global(.server-icon > :first-child) {
      animation: none;
    }
  }

  @media (max-width: 760px) {
    .head.asleep > :global(.help-button) {
      top: 0;
    }
    .head.asleep .back {
      position: absolute;
      top: 0;
      left: 0;
    }
    .head.asleep .phone-dot {
      display: none;
    }
    .head.asleep .join {
      align-self: center;
      height: auto;
    }
  }

  /* Phones: the name with the address or the state under it, and Start or Stop as a square */
  @media (max-width: 760px) {
    .head {
      display: grid;
      grid-template-columns: auto auto minmax(0, 1fr) auto auto;
      gap: 2px 8px;
    }
    .head > :global(.server-icon),
    .status .dot {
      display: none;
    }
    .back {
      grid-row: 1 / 3;
      display: grid;
      margin-right: 4px;
    }
    .back .arrow {
      margin-left: 4px;
      transform: rotate(135deg);
    }
    .who {
      display: contents;
    }
    h1 {
      grid-area: 1 / 2;
      font-size: 18px;
    }
    .long {
      font-size: 15.5px;
      letter-spacing: -0.02em;
    }
    .phone-dot {
      grid-area: 1 / 3;
      display: block;
    }
    .actions {
      grid-area: 1 / 4 / 3 / 5;
    }
    .head > :global(.help-button) {
      grid-area: 1 / 5 / 3 / 6;
    }
    .status,
    .join {
      grid-area: 2 / 2 / 3 / 4;
      height: 32px;
      font-size: 13.5px;
      transition: opacity 0.25s;
    }
    .join {
      justify-self: start;
      max-width: 100%;
    }
    .head.has-address .status,
    .head:not(.has-address) .join:not(.both) {
      opacity: 0;
      pointer-events: none;
    }
    .join :global(.btn) {
      position: relative;
      max-width: 100%;
      height: 32px;
      padding: 0 11px;
      font-weight: 500;
      border-radius: 9px;
    }
    /* Easy to press: a bit more than what you see */
    .join :global(.btn)::after {
      content: "";
      position: absolute;
      inset: -6px 0;
    }
    .head .join.both {
      grid-area: 3 / 1 / 4 / 6;
      justify-self: stretch;
      gap: 6px 10px;
      height: auto;
      margin: 8px 0 0;
    }
    .both :global(.btn)::after {
      inset: -3px 0;
    }
    .join .steam {
      display: none; /* phones have no Steam */
    }
    .join :global(.mono) {
      font-size: 12.5px;
    }
    .join .filling-button {
      font-size: 12.5px;
    }
  }
</style>
