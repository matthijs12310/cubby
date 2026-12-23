<!-- The address and the port of a Terraria server, or the addresses for Java and Bedrock. Each has its own button. -->
<script>
  import CopyButton from "./CopyButton.svelte";

  let { address, bedrock = "" } = $props();
  const [host, port = "7777"] = $derived(address.split(":"));
</script>

<div class="parts">
  {#if bedrock}
    <span class="dim small">Java</span><CopyButton text={address} />
    <span class="dim small">Bedrock</span><CopyButton text={bedrock} />
  {:else}
    <span class="dim small">Address</span><CopyButton text={host} />
    <span class="dim small">Port</span><CopyButton text={port} what="Port" />
  {/if}
</div>

<style>
  .parts {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 8px 12px;
  }
  .parts :global(.btn) {
    justify-content: space-between;
  }
</style>
