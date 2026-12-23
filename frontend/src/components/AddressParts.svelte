<!-- The address and the port of a Terraria server, each with its own button. -->
<script>
  import CopyButton from "./CopyButton.svelte";

  let { address } = $props();
  const [host, port = "7777"] = $derived(address.split(":"));
</script>

<div class="parts">
  <span class="dim small">Address</span><CopyButton text={host} />
  <span class="dim small">Port</span><CopyButton text={port} what="Port" />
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
