<!-- The address where players join. A press opens the same choices as for a new server. -->
<script>
  import Group from "./Group.svelte";
  import CopyButton from "../../components/CopyButton.svelte";
  import FadingText from "../../components/FadingText.svelte";
  import Fill from "../../components/Fill.svelte";
  import Icon from "../../components/Icon.svelte";
  import { ADDRESSES, bedrockAddress, isBedrock, MINEKUBE_ENDING } from "../../lib/minecraft.js";
  import { wizard } from "../../wizard/wizard.svelte.js";
  import { playitProgress } from "../playit-progress.js";

  let { server } = $props();

  const kind = $derived(
    ADDRESSES.find(({ id }) => id === (isBedrock(server) ? "playit" : server.address || "modal")),
  );
  const connecting = $derived(playitProgress(server));
  const address = $derived(
    {
      playit: server.playit_address || "Not connected yet",
      minekube: `${server.minekube_name}${MINEKUBE_ENDING}`,
      modal: "New address each start",
    }[kind.id],
  );
  const bedrock = $derived(isBedrock(server) ? "" : bedrockAddress(server));
  const isAddress = $derived(!connecting && kind.id !== "modal");
</script>

<Group icon="link" title="Join address" note={kind.name}>
  <button type="button" class="address" onclick={() => wizard.openForAddress(server)}>
    {#if connecting}<Fill part={connecting.part} />{/if}
    <Icon name={kind.icon} size={20} />
    <span>
      <b>{kind.name}</b>
      <small class={{ mono: isAddress }}><FadingText text={connecting ? connecting.text : address} /></small>
    </span>
    <i class="arrow"></i>
  </button>
  {#if bedrock}
    <div class="row for-bedrock" title="For Bedrock players. Port 19132">
      <Icon name="phone" /><span class="grow"><CopyButton text={bedrock} /></span>
    </div>
  {/if}
</Group>

<style>
  .address {
    position: relative;
    display: flex;
    align-items: center;
    gap: 13px;
    width: 100%;
    min-height: 52px;
    padding: 6px 12px;
    overflow: hidden;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 11px;
    transition:
      border-color 0.15s,
      transform 0.14s;
  }
  .address:hover {
    border-color: var(--dim);
  }
  .address:active {
    transform: scale(0.98);
  }
  .for-bedrock {
    gap: 13px;
    padding-left: 13px;
  }
  .address > :global(*) {
    position: relative;
  }
  .address > :global(.fill) {
    position: absolute;
    inset: 0;
    pointer-events: none;
  }
  .address > span {
    flex: 1;
    min-width: 0;
  }
  b,
  small {
    display: block;
  }
  small {
    color: var(--dim);
    font-size: 12.5px;
    overflow-wrap: anywhere;
  }
</style>
