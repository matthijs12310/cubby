<!-- One group of addresses. It is a connection with playit.gg, and one server at a time can be on with it. -->
<script>
  import Icon from "../components/Icon.svelte";
  import List from "../components/List.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import Spinner from "../components/Spinner.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask, openBubble } from "../lib/bubble.svelte.js";
  import { findServer } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import {
    addAddress,
    ADDRESS_KINDS,
    connect,
    loadPlayit,
    playit,
    removeConnection,
  } from "../lib/playit.svelte.js";
  import Address from "./Address.svelte";
  import KindPicker from "./KindPicker.svelte";

  let { connection, number } = $props();

  const message = new Message();
  const user = $derived(findServer(connection.used_by));
  const items = $derived([
    ...connection.addresses,
    ...(playit.making[connection.id] ?? []).map((type, index) => ({ id: `new ${index}`, type, isNew: true })),
  ]);

  async function add(event) {
    const type = await openBubble(event.currentTarget, KindPicker);
    if (!type) return;
    message.clear();
    addAddress(connection, type).catch((error) => message.error(error.message));
  }

  async function connectAgain(_, busy) {
    busy();
    await connect({ old: connection });
  }

  async function remove(button, busy) {
    const text =
      "Its addresses are deleted too. You need to delete its agent on playit.gg yourself. You get the link after this.";
    if (!(await ask(button, "Remove this group?", text, "Remove"))) return false;
    busy();
    await removeConnection(connection);
  }
</script>

<div class="connection">
  <div class="row head">
    <h2>Group {number}</h2>
    <span class="grow"></span>
    <span class={["row now one-line", { on: user }]} title="One server per group can be on">
      <i class={["dot", { on: user }]}></i><span class="one-line"
        >{user ? `${user.name} is on` : "None on"}</span
      >
    </span>
    <WorkButton
      icon="x"
      class="compact square"
      {message}
      onclick={remove}
      title="Remove this group"
      aria-label="Remove this group"
    />
  </div>
  {#if connection.bad_key}
    <Notice kind="bad" title="playit.gg stopped this group" text="Connect again to get new addresses.">
      <WorkButton class="primary compact" {message} onclick={connectAgain}>Connect again</WorkButton>
    </Notice>
  {:else if connection.problem}
    <Notice title="The addresses could not be loaded" text={connection.problem}>
      <button type="button" class="btn compact" onclick={loadPlayit}>Try again</button>
    </Notice>
  {/if}
  <MessageLine message={message.current} />

  <List {items} gap={12}>
    {#snippet item(address)}
      {#if address.isNew}
        <div class="row new">
          <Spinner /><span class="grow">Making the address</span>
          <span class="dim small">{ADDRESS_KINDS.find(({ id }) => id === address.type).name}</span>
        </div>
      {:else}
        <Address {connection} {address} />
      {/if}
    {/snippet}
  </List>

  {#if !connection.problem}
    <button type="button" class="add" onclick={add}><Icon name="plus" />Add an address</button>
  {/if}
</div>

<style>
  .connection {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 20px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 18px;
  }
  .head {
    gap: 12px;
  }
  h2 {
    font-size: 17px;
    white-space: nowrap;
  }
  .now {
    gap: 8px;
    color: var(--dim);
  }
  .now.on {
    color: var(--running);
  }
  .new {
    min-height: 62px;
    padding: 0 16px;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 14px;
  }
  .add {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    min-height: 60px;
    color: var(--dim);
    border: 1.5px dashed var(--line);
    border-radius: 14px;
    transition:
      border-color 0.15s,
      color 0.15s,
      transform 0.14s;
  }
  .add:hover {
    color: var(--accent);
    border-color: var(--accent);
  }
  .add:active {
    transform: scale(0.985);
  }
  @media (max-width: 760px) {
    .connection {
      padding: 14px;
    }
  }
</style>
