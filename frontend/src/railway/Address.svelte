<!-- One line of the list: an address on Railway, and the server that starts when someone joins it. -->
<script>
  import CopyIconButton from "../components/CopyIconButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import ServerSelect from "../components/ServerSelect.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { findServer } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { deleteAddress, repairAddress, switchTo } from "../lib/railway.svelte.js";

  let {
    address,
    /** The servers that can have an address: a list of [id, name] */
    options,
  } = $props();

  const STATUS = { awake: "Awake", asleep: "Asleep", starting: "Starting" };
  const message = new Message();
  const cut = $derived(address.address.indexOf("."));

  async function pick(id, list) {
    message.clear();
    try {
      await switchTo(address, id);
    } catch (error) {
      message.error(error.message);
      list.value = address.server;
    }
  }

  async function repair(_, busy) {
    message.clear();
    busy();
    await repairAddress(address);
  }

  async function remove(button, busy) {
    const text = `Joining it does not start ${findServer(address.server)?.name ?? "the server"} any more. You can't get the same one back.`;
    if (!(await ask(button, "Delete this address?", text, "Delete"))) return false;
    busy();
    await deleteAddress(address);
  }
</script>

<div class="line">
  <div class="row address">
    <span class="name" title={address.address}
      ><b>{address.address.slice(0, cut)}</b><span>{address.address.slice(cut)}</span></span
    >
    <CopyIconButton text={address.address} label="Copy the address" />
  </div>
  <div class="server">
    <ServerSelect value={address.server} {options} onpick={pick} aria-label="Server that it starts" />
  </div>
  <div class={["row status dim", address.status]}>
    {#if address.status === "stopped"}
      <WorkButton
        class="compact"
        icon="undo"
        {message}
        onclick={repair}
        title="The listener does not run on Railway">Repair</WorkButton
      >
    {:else if STATUS[address.status]}
      {#if address.status === "asleep"}<Icon name="moon" size={16} />{:else}<i
          class={["dot", { on: address.status === "awake" }]}
        ></i>{/if}
      {STATUS[address.status]}
    {/if}
  </div>
  <WorkButton
    icon="x"
    class="square"
    {message}
    onclick={remove}
    title="Delete this address"
    aria-label="Delete this address"
  />
</div>
<MessageLine message={message.current} />

<style>
  .line {
    display: grid;
    grid-template-columns: var(--columns);
    align-items: center;
    gap: 20px;
    padding: 14px 0;
  }
  .address {
    min-width: 0;
  }
  .name {
    min-width: 0;
    color: var(--dim);
    font: 14px/1.35 var(--mono);
    overflow-wrap: anywhere;
  }
  .name b {
    color: var(--ink);
    font-size: 17px;
    font-weight: 500;
  }
  .status {
    gap: 8px;
    font-size: 14px;
  }
  .status.awake {
    color: var(--running);
  }
  @media (max-width: 760px) {
    .line {
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 12px;
    }
    .address {
      justify-content: space-between;
    }
    .name span {
      display: block;
      font-size: 13px;
    }
    .server {
      grid-area: 2 / 1 / 3 / 3;
    }
    .status {
      grid-area: 3 / 1 / 4 / 3;
    }
    .status:empty {
      display: none;
    }
  }
</style>
