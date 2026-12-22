<!-- Join to start: a small listener on Railway waits for players. -->
<script>
  import CopyButton from "../../components/CopyButton.svelte";
  import RailwayConnect from "../../components/RailwayConnect.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const address = $derived(form.draft?.gate_address);
</script>

<Title
  text={address ? "Connected" : "Connect Railway"}
  about={address ? "Players join this address" : "It waits for players while the server is off"}
/>
<div class="column">
  {#if address}<CopyButton text={address} />{/if}
  <RailwayConnect
    {address}
    serverId={async () => (await form.makeDraft()).id}
    onconnected={(server) => (form.draft = { ...form.draft, ...server })}
  />
</div>

<style>
  .column {
    display: grid;
    justify-items: center;
    gap: 12px;
  }
</style>
