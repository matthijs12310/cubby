<!-- The first page: what is on, what it costs, and a card for every service. -->
<script>
  import Icon from "../components/Icon.svelte";
  import RollingNumber from "../components/RollingNumber.svelte";
  import { data } from "../lib/data.svelte.js";
  import { oldPage } from "../lib/old-page.js";
  import { priceText } from "../lib/text.js";
  import CardList from "./CardList.svelte";
  import { serverCard, windowsCard } from "./cards.js";

  const games = $derived(data.servers.map((server) => serverCard(server, data.latest)));
  const desktops = $derived(
    data.windows ? [windowsCard(data.windows, data.windowsSize, data.windowsStopping)] : [],
  );
  // One part per kind of service. A new kind is one more line here.
  const kinds = $derived([
    { id: "games", icon: "cube", name: "Games", cards: games, canAdd: true },
    { id: "desktops", icon: "monitor", name: "Desktops", cards: desktops },
  ]);

  const services = $derived([...games, ...desktops].filter((card) => !card.draft));
  const costs = $derived(services.map((card) => card.costs).filter(Boolean));
  const sum = (numbers) => numbers.reduce((total, number) => total + number, 0);
  const costNow = $derived(
    costs.length
      ? priceText({ low: sum(costs.map((cost) => cost.low)), high: sum(costs.map((cost) => cost.high)) })
      : "$0.00/h",
  );
  const playersOnline = $derived(
    sum(games.filter((card) => card.costs).map((card) => card.server.state.players?.length ?? 0)),
  );
</script>

{#snippet helpButton()}
  <button
    type="button"
    class="btn sq qm"
    data-help
    aria-expanded="false"
    aria-controls="help"
    title="Help"
    aria-label="Help">?</button
  >
{/snippet}

<h1 class="sr">Home</h1>

<!-- Only on phones. Computers have the menu on the left. -->
<div class="hb">
  <Icon name="cube" size={24} /><strong class="g">Cubby</strong>
  {@render helpButton()}
  <button
    type="button"
    class="btn sq"
    title="Theme"
    aria-label="Theme"
    onclick={(event) => oldPage.openThemes(event.currentTarget)}
  >
    <Icon name="paint" />
  </button>
  <button type="button" class="btn sq" data-act="logout" title="Log out" aria-label="Log out"
    ><Icon name="out" /></button
  >
</div>

<div class="stats">
  {#if data.loaded}
    <div class="card f" title="On">
      <Icon name="bolt" size={22} /><RollingNumber text="{costs.length}/{services.length}" />
    </div>
    <div class="card f" title="Players online">
      <Icon name="users" size={22} /><RollingNumber text={playersOnline} />
    </div>
    <div class="card f" title="Cost now"><RollingNumber text={costNow} /></div>
  {:else}
    <div class="card f"><Icon name="bolt" size={22} /></div>
    <div class="card f"><Icon name="users" size={22} /></div>
    <div class="card f"></div>
  {/if}
  {@render helpButton()}
</div>

<div class="kinds" id="homeList">
  {#if data.problem}
    <p class="note">Could not load the servers: {data.problem}</p>
  {:else if data.loaded}
    {#each kinds as kind (kind.id)}
      {#if kind.cards.length || kind.canAdd}
        <section>
          <h2><Icon name={kind.icon} />{kind.name}</h2>
          <CardList cards={kind.cards} canAdd={kind.canAdd} />
        </section>
      {/if}
    {/each}
  {/if}
</div>

<style>
  .stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr)) auto;
    gap: 14px;
  }
  .stats :global(.i) {
    color: var(--dim);
  }
  .stats .qm {
    width: 52px;
    height: auto;
    min-height: 40px;
    margin: 0;
    border-radius: 14px;
  }
  .kinds {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  h2 {
    margin-bottom: 8px;
  }

  /* Phones */
  @media (max-width: 760px) {
    .stats {
      grid-template-columns: auto auto 1fr;
      gap: 8px;
    }
    .stats .card {
      padding: 12px;
    }
    .stats .qm {
      display: none;
    }
  }
</style>
