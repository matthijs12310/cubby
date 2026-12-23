<!-- One address of playit.gg, and the server that has it. -->
<script>
  import CopyAddress from "../components/CopyAddress.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Select from "../components/Select.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import Spinner from "../components/Spinner.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { data, findServer } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { ADDRESS_KINDS, assign, deleteAddress } from "../lib/playit.svelte.js";

  let { connection, address } = $props();

  const message = new Message();
  const problem = $derived(address.problem);
  // The same one after a refresh, or it shakes every time.
  const problemMessage = $derived(problem ? { text: problem, isError: true } : null);
  const kind = $derived(ADDRESS_KINDS.find(({ id }) => id === address.type));
  const server = $derived(findServer(address.server));
  const isOn = $derived(!!server && connection.used_by === server.id);
  // Players of Bedrock type only the name. The port is always 19132.
  const shown = $derived(kind?.name === "Bedrock" ? address.address.split(":")[0] : address.address);
  const cut = $derived(shown.indexOf(".") < 0 ? shown.length : shown.indexOf("."));
  const options = $derived([
    ["", "No server"],
    ...data.servers
      .filter(({ id }) => id === address.server || address.fits.includes(id))
      .map(({ id, name }) => [id, name]),
  ]);

  async function pick(id, list) {
    message.clear();
    try {
      await assign(connection, address, id);
    } catch (error) {
      message.error(error.message);
      list.value = address.server;
    }
  }

  async function remove(button, busy) {
    const text = server ? `${server.name} loses this address.` : "You can't get the same one back.";
    if (!(await ask(button, "Delete this address?", text, "Delete"))) return false;
    busy();
    await deleteAddress(connection, address);
  }
</script>

<div class={["address", { on: isOn }]}>
  <div class="row">
    {#if shown}
      <span class="name grow" title={address.address}><b>{shown.slice(0, cut)}</b>{shown.slice(cut)}</span>
    {:else if address.problem}
      <span class="grow">No address</span>
    {:else}
      <Spinner /><span class="grow">Making the address</span>
    {/if}
    {#if kind}
      <span class="row kind" title={kind.name}
        ><Icon name={kind.icon} size={15} /><span>{kind.name}</span></span
      >
    {/if}
    {#if shown}<CopyAddress address={shown} hasTwoFields={address.type === "terraria"} />{/if}
    <WorkButton
      icon="x"
      class="square"
      {message}
      onclick={remove}
      title="Delete this address"
      aria-label="Delete this address"
    />
  </div>
  <MessageLine message={problemMessage} />
  {#if shown}
    <div class={["pick", { nobody: !server }]}>
      {#if server}<ServerIcon {server} size={20} />{:else}<Icon name="plus" size={18} />{/if}
      <Select value={address.server} {options} onpick={pick} aria-label="Server with this address" />
    </div>
  {/if}
  <MessageLine message={message.current} />
</div>

<style>
  .address {
    display: grid;
    gap: 12px;
    padding: 14px 16px;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 14px;
    transition: border-color 0.3s;
  }
  .address.on {
    border-color: var(--accent);
  }
  .name {
    color: var(--dim);
    font: 14px/1.35 var(--mono);
    overflow-wrap: anywhere;
  }
  .name b {
    color: var(--ink);
    font-size: 17px;
    font-weight: 500;
  }
  .kind {
    gap: 6px;
    color: var(--dim);
    font-size: 13.5px;
  }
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
  @media (max-width: 760px) {
    .name {
      font-size: 13px;
    }
    .name b {
      font-size: 16px;
    }
    .kind span {
      display: none;
    }
  }
</style>
