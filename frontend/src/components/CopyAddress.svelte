<!-- A square button that copies an address. Terraria asks for the address and the port in two fields, so there it opens
     both of them. -->
<script>
  import { openBubble } from "../lib/bubble.svelte.js";
  import AddressParts from "./AddressParts.svelte";
  import CopyIconButton from "./CopyIconButton.svelte";
  import Icon from "./Icon.svelte";

  let { address, hasTwoFields = false } = $props();
</script>

{#if hasTwoFields}
  <button
    type="button"
    class="btn square"
    title={address}
    aria-label="Copy the address"
    onclick={(event) => openBubble(event.currentTarget, AddressParts, { address })}
    ><Icon name="copy" /></button
  >
{:else}
  <CopyIconButton text={address} label="Copy the address" />
{/if}
