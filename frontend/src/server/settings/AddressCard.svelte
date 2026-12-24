<!-- The address where players join. A press opens the same choices as for a new server. -->
<script>
  import Group from "./Group.svelte";
  import MinekubeName from "./MinekubeName.svelte";
  import BedrockPlayers from "./BedrockPlayers.svelte";
  import FadingText from "../../components/FadingText.svelte";
  import Icon from "../../components/Icon.svelte";
  import { ADDRESSES, canAddBedrock, isBedrock, MINEKUBE_ENDING } from "../../lib/minecraft.js";
  import { linkTo, open } from "../../lib/page.svelte.js";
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
  const canFriendsStart = $derived(!!(server.wake_token || server.gate_token));
  const isAddress = $derived(!connecting && kind.id !== "modal");
</script>

<Group icon="link" title="Join address">
  <button type="button" class="address" onclick={() => wizard.openForAddress(server)}>
    {#if connecting}<cube-draw key="{server.id}:playit:false" to={connecting.part}></cube-draw>
    {:else}<Icon name={kind.icon} size={20} />{/if}
    <span>
      <b>{kind.name}</b>
      <small class={{ mono: isAddress }}><FadingText text={connecting ? connecting.text : address} /></small>
    </span>
    <i class="arrow"></i>
  </button>
  {#if kind.id === "minekube"}<MinekubeName {server} />
  {:else if canAddBedrock(server)}<BedrockPlayers {server} />{/if}
  {#if kind.id === "playit"}
    <a class="btn compact manage" href={linkTo.playit()}><Icon name="gear" size={16} />Manage addresses</a>
  {/if}
  <div class="friends">
    <span class="dim">{canFriendsStart ? "Friends can start it" : "Let friends start it too"}</span>
    <button
      type="button"
      class="btn compact"
      onclick={() => open(linkTo.server(server.id, "settings", "friends"))}
      ><Icon name="play" size={16} />{canFriendsStart ? "Change" : "Set up"}</button
    >
  </div>
</Group>

<style>
  .friends {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--line);
  }
  .manage {
    align-self: flex-start;
    justify-self: start;
    margin-top: 6px;
  }
  .address {
    display: flex;
    align-items: center;
    gap: 13px;
    width: 100%;
    min-height: 52px;
    padding: 6px 12px;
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
