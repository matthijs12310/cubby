<!-- The addresses on Railway: which there are, and which server each one starts. -->
<script>
  import Icon from "../components/Icon.svelte";
  import List from "../components/List.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import Path from "../components/Path.svelte";
  import RailwayConnect from "../components/RailwayConnect.svelte";
  import Spinner from "../components/Spinner.svelte";
  import Header from "../connections/Header.svelte";
  import { openBubble } from "../lib/bubble.svelte.js";
  import { data, findServer, isReady } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { isBedrock, isTerraria } from "../lib/minecraft.js";
  import { openDown } from "../lib/motion.svelte.js";
  import { addAddress, loadRailway, railway } from "../lib/railway.svelte.js";
  import Address from "./Address.svelte";
  import ServerPicker from "./ServerPicker.svelte";

  loadRailway();

  const LIMIT = {
    title: "Why is there a limit?",
    text: "Every address is a small program that runs on Railway. Their trial runs 5 of them, the Free plan 3, and a paid plan more. Cubby can't change that.",
    link: "https://railway.com/pricing",
    name: "Plans of Railway",
  };
  const message = new Message();

  const servers = $derived(data.servers.filter((one) => isReady(one) && !isTerraria(one) && !isBedrock(one)));
  const options = $derived(servers.map(({ id, name }) => [id, name]));
  const withoutAddress = $derived(
    servers.filter(
      ({ id }) => !railway.making.includes(id) && !railway.addresses.some(({ server }) => server === id),
    ),
  );
  const left = $derived(railway.places - railway.used - railway.making.length);
  const items = $derived([
    ...railway.addresses.map((address) => ({ id: address.address, address })),
    ...railway.making
      .filter((id) => !railway.addresses.some(({ server }) => server === id))
      .map((id) => ({ id: `new ${id}`, server: findServer(id) })),
  ]);
  const whyNot = $derived(
    railway.isFull || left <= 0
      ? `All ${railway.places} are in use`
      : withoutAddress.length
        ? ""
        : "Every server has one",
  );

  async function add(event) {
    const id = await openBubble(event.currentTarget, ServerPicker, { servers: withoutAddress });
    if (!id) return;
    message.clear();
    addAddress(id).catch((error) => message.error(error.message));
  }
</script>

<div class="page">
  <Header title="Railway" used={railway.used} places={railway.connected ? railway.places : 0} limit={LIMIT} />

  {#if !railway.loaded}
    <div class="middle">
      {#if railway.problem}
        <Notice kind="bad" title="Your addresses could not be loaded" text={railway.problem}>
          <button type="button" class="btn compact" onclick={loadRailway}>Try again</button>
        </Notice>
      {:else}<cube-load></cube-load>{/if}
    </div>
  {:else}
    {#if !railway.connected}
      <div class={{ middle: !railway.addresses.length }} transition:openDown>
        <div class="connect">
          {#if railway.addresses.length}
            <b>Railway is not connected</b>
            <span class="dim">Your addresses still work, but you can't make new ones</span>
          {:else}
            <b class="big">Connect Railway</b>
            <span class="dim">A friend joins the address, and the server starts</span>
            <Path
              steps={[
                ["Make a free account", "About 2 minutes, one time"],
                ["Press the button to approve", "So Cubby can use it"],
                ["Come back here", "Then you make addresses"],
              ]}
            />
          {/if}
          <RailwayConnect onconnected={loadRailway} />
        </div>
      </div>
    {/if}
    {#if railway.connected || railway.addresses.length}
      <p class="dim about">A friend joins the address, and the server starts.</p>
      {#if railway.warning}<Notice title={railway.warning} text="Your addresses still work." />{/if}
      <section class="card">
        {#if items.length}
          <div class="titles dim small" transition:openDown>
            <span>Friends join</span><span>Starts</span><span>Listener</span>
          </div>
        {/if}
        <List {items} gap={0}>
          {#snippet item({ address, server })}
            <div class="item">
              {#if address}
                <Address {address} {options} />
              {:else}
                <div class="row new">
                  <Spinner /><span class="grow">Making the address of {server?.name ?? "the server"}</span>
                  <span class="dim small">Up to a minute</span>
                </div>
              {/if}
            </div>
          {/snippet}
        </List>
        <MessageLine message={message.current} />
        {#if railway.connected}
          <button type="button" class="add" disabled={!!whyNot} onclick={add}>
            <Icon name="plus" /><span class="grow">Add an address</span>
            <span class="small">{whyNot || `${left} left`}</span>
          </button>
        {/if}
      </section>
    {/if}
  {/if}
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-height: 100%;
  }
  .middle {
    flex: 1;
    display: grid;
    place-items: center;
  }
  .connect {
    display: grid;
    justify-items: center;
    gap: 10px;
    text-align: center;
  }
  .connect :global(.path) {
    text-align: left;
  }
  .about {
    margin: 0;
  }
  .card {
    --columns: minmax(0, 1.5fr) minmax(0, 1fr) 104px 42px;
    padding: 6px 20px;
  }
  .titles {
    display: grid;
    grid-template-columns: var(--columns);
    gap: 20px;
    padding: 12px 0 4px;
  }
  .item {
    border-bottom: 1px solid var(--line);
  }
  .new {
    min-height: 74px;
  }
  .add {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    min-height: 60px;
    color: var(--dim);
    text-align: left;
    transition: color 0.15s;
  }
  .add:hover:not(:disabled) {
    color: var(--accent);
  }
  .add:disabled {
    cursor: default;
  }
  @media (max-width: 760px) {
    .card {
      padding: 4px 14px;
    }
    .titles {
      display: none;
    }
  }
</style>
