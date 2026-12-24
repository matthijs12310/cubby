<!-- On a phone, above the menu, so your thumb can reach it: Home, the address, Restart, and Start or Stop. -->
<script>
  import AddressParts from "../components/AddressParts.svelte";
  import CopyButton from "../components/CopyButton.svelte";
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import { openBubble } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { bedrockNow, isTerraria, joinNow } from "../lib/minecraft.js";
  import { linkTo, open } from "../lib/page.svelte.js";
  import { playitProgress } from "./playit-progress.js";
  import FirstTime, { isFirstTime } from "./FirstTime.svelte";
  import ServerPower from "./ServerPower.svelte";

  let { server } = $props();

  const message = new Message();
  const connecting = $derived(playitProgress(server));
  const { address } = $derived(joinNow(server));
  const bedrock = $derived(bedrockNow(server));
</script>

<MessageLine message={message.current} />
<div class={["dock", { first: address && isFirstTime(server) }]}>
  <button type="button" class="btn square" title="Home" aria-label="Home" onclick={() => open(linkTo.home())}>
    <Icon name="home" size={20} />
  </button>
  {#if connecting}
    <button type="button" class="btn filling-button draw address" disabled>
      <cube-draw key="{server.id}:playit:false" to={connecting.part}></cube-draw><FadingText
        text={connecting.text}
      />
    </button>
  {:else if bedrock || (address && isTerraria(server))}
    <!-- Two things to copy -->
    <button
      type="button"
      class="btn address"
      aria-label="Copy the address"
      onclick={(event) => openBubble(event.currentTarget, AddressParts, { address, bedrock })}
    >
      <span class="mono one-line">{address}</span><Icon name="copy" size={16} />
    </button>
  {:else if address}
    <CopyButton class="address" text={address} />
  {/if}
  {#if address && !connecting && isFirstTime(server)}<FirstTime {server} isAbove />{/if}
  <ServerPower {server} {message} isSmall={!!(connecting || address)} showLabel />
</div>

<style>
  .dock {
    position: relative;
    display: flex;
    gap: 8px;
    padding: 4px 0 10px;
  }
  .dock :global(.btn) {
    height: 46px;
    border-radius: 13px;
  }
  .dock :global(.btn.square) {
    flex: none;
    width: 46px;
  }
  .dock > :global(.address) {
    flex: 1;
    justify-content: space-between;
    min-width: 0;
    padding: 0 13px;
    font-size: 13px;
    font-weight: 500;
  }
  .dock.first > :global(.address) {
    border-color: var(--accent);
  }
  .dock > .filling-button {
    justify-content: center;
  }
  .dock > :global(.actions) {
    flex: none;
    gap: 8px;
  }
  /* Stop is at the edge */
  .dock > :global(.actions.on) {
    flex-direction: row-reverse;
  }
  /* No address: Start, Stop or the cube takes the room */
  .dock:not(:has(> :global(.address))) > :global(.actions) {
    flex: 1;
  }
  .dock > :global(.actions .btn:not(.square)) {
    flex: 1;
  }
</style>
