<!-- A list to pick the server that has an address. The picture of the server is in it. -->
<script>
  import { findServer } from "../lib/data.svelte.js";
  import Icon from "./Icon.svelte";
  import Select from "./Select.svelte";
  import ServerIcon from "./ServerIcon.svelte";

  let {
    /** The id of the server, or "" */
    value,
    options,
    onpick,
    ...attributes
  } = $props();

  const server = $derived(findServer(value));
</script>

<div class={["pick", { nobody: !server }]}>
  {#if server}<ServerIcon {server} size={20} />{:else}<Icon name="plus" size={18} />{/if}
  <Select {value} {options} {onpick} {...attributes} />
</div>

<style>
  .pick {
    position: relative;
  }
  .pick > :global(.icon),
  .pick > :global(img) {
    position: absolute;
    left: 13px;
    top: 50%;
    translate: 0 -50%;
    pointer-events: none;
  }
  .pick :global(select) {
    height: 46px;
    padding-left: 44px;
  }
  .nobody,
  .nobody :global(select) {
    color: var(--dim);
  }
</style>
