<!-- The address where players join. A press opens the same choices as for a new server. -->
<script>
  import FadingText from "../../components/FadingText.svelte";
  import Fill from "../../components/Fill.svelte";
  import Icon from "../../components/Icon.svelte";
  import { ADDRESSES, MINEKUBE_ENDING } from "../../lib/minecraft.js";
  import { wizard } from "../../wizard/wizard.svelte.js";
  import { playitProgress } from "../playit-progress.js";

  let { server } = $props();

  const kind = $derived(ADDRESSES.find(({ id }) => id === (server.address || "modal")));
  const connecting = $derived(playitProgress(server));
  const address = $derived(
    {
      playit: server.playit_address || "Not connected yet",
      minekube: `${server.minekube_name}${MINEKUBE_ENDING}`,
      modal: "New address each start",
    }[kind.id],
  );
  const isAddress = $derived(!connecting && kind.id !== "modal");
</script>

<div class="card col">
  <h2><Icon name="link" />Join address</h2>
  <button type="button" class="adr" onclick={() => wizard.openForAddress(server)}>
    {#if connecting}<Fill part={connecting.part} />{/if}
    <Icon name={kind.icon} size={20} />
    <span>
      <b>{kind.name}</b>
      <small class={{ m: isAddress }}><FadingText text={connecting ? connecting.text : address} /></small>
    </span>
    <i class="chev"></i>
  </button>
</div>

<style>
  .adr {
    position: relative;
    display: flex;
    align-items: center;
    gap: 13px;
    width: 100%;
    min-height: 52px;
    padding: 6px 12px;
    overflow: hidden;
    background: var(--in);
    border: 1px solid var(--line);
    border-radius: 11px;
    transition:
      border-color 0.15s,
      transform 0.14s;
  }
  .adr:hover {
    border-color: var(--dim);
  }
  .adr:active {
    transform: scale(0.98);
  }
  .adr > :global(*) {
    position: relative;
  }
  .adr > :global(.fill) {
    position: absolute;
    inset: 0;
    pointer-events: none;
  }
  .adr > span {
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
