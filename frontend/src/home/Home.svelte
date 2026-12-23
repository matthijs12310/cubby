<!-- The first page: what is on, what it costs, and a card for every service. -->
<script>
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import RollingNumber from "../components/RollingNumber.svelte";
  import ThemeButton from "../components/ThemeButton.svelte";
  import { data } from "../lib/data.svelte.js";
  import { isDevbox } from "../lib/desktops.svelte.js";
  import { listedServers } from "../lib/listed-servers.svelte.js";
  import { page } from "../lib/page.svelte.js";
  import { followPlayers } from "../lib/players.svelte.js";
  import { screen } from "../lib/screen.svelte.js";
  import { isRunning } from "../lib/servers.svelte.js";
  import { logOut } from "../lib/service-worker.js";
  import { serverMessage } from "../lib/settings.svelte.js";
  import { priceText } from "../lib/text.js";
  import CardList from "./CardList.svelte";
  import Credit from "./Credit.svelte";
  import { desktopCard, serverCard } from "./cards.js";

  const games = $derived(listedServers().map((server) => serverCard(server, data.latest)));
  const desktops = $derived(data.desktops.filter((desktop) => !isDevbox(desktop)).map(desktopCard));
  const devboxes = $derived(data.desktops.filter(isDevbox).map(desktopCard));
  // One part per kind of service. A new kind is one more line here.
  const kinds = $derived([
    { id: "games", icon: "cube", name: "Games", cards: games, canAdd: true },
    { id: "desktops", icon: "monitor", name: "Desktops", cards: desktops, canAdd: desktops.length > 0 },
    { id: "devboxes", icon: "code", name: "Devboxes", cards: devboxes, canAdd: devboxes.length > 0 },
  ]);

  const services = $derived([...games, ...desktops, ...devboxes].filter((card) => !card.draft));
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

  // Every server that runs tells at once who joins or leaves.
  const running = $derived(
    page.name === "home" && screen.isVisible
      ? data.servers
          .filter((server) => !server.draft && isRunning(server))
          .map(({ id }) => id)
          .join(" ")
      : "",
  );
  $effect(() => {
    const stops = running
      .split(" ")
      .filter(Boolean)
      .map((id) => followPlayers(id));
    return () => stops.forEach((stop) => stop());
  });
</script>

<h1 class="for-readers">Home</h1>

<!-- Only on phones. Computers have the menu on the left. -->
<div class="phone-top">
  <Icon name="cube" size={24} /><strong class="grow" data-comes-in>Cubby</strong>
  <HelpButton />
  <ThemeButton class="btn square" title="Theme" aria-label="Theme"><Icon name="paint" /></ThemeButton>
  <button type="button" class="btn square" title="Log out" aria-label="Log out" onclick={logOut}
    ><Icon name="out" /></button
  >
</div>

<div class="stats">
  {#if data.loaded}
    <div class="card row" title="On">
      <Icon name="power" size={22} /><RollingNumber text="{costs.length}/{services.length}" />
    </div>
    <div class="card row" title="Players online">
      <Icon name="users" size={22} /><RollingNumber text={playersOnline} />
    </div>
    <div class="card row" title="Cost now"><RollingNumber text={costNow} /></div>
    <Credit isOpen={page.name === "home"} />
  {:else}
    <div class="card row"><Icon name="power" size={22} /></div>
    <div class="card row"><Icon name="users" size={22} /></div>
    <div class="card row"></div>
    <div class="card row"><Icon name="wallet" size={22} /></div>
  {/if}
  <HelpButton />
</div>
<MessageLine message={serverMessage.current} />

<div class="kinds">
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
  .phone-top {
    display: none;
  }
  .stats {
    display: flex;
    gap: 14px;
  }
  .stats > :global(.card) {
    flex: 1 1 0;
    min-width: 0;
  }
  .stats :global(.icon) {
    color: var(--dim);
  }
  .stats :global(.help-button) {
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
    .phone-top {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 18px;
    }
    .phone-top > :global(.icon) {
      color: var(--accent);
    }
    .phone-top > :global(.help-button) {
      margin: 0;
    }
    .phone-top strong {
      font-weight: 700;
    }
    .stats {
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 8px;
    }
    .stats .card {
      padding: 12px;
    }
    .stats :global(.help-button) {
      display: none;
    }
  }
</style>
