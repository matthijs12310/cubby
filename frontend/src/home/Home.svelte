<!-- The first page: what it costs, and a card for every service. -->
<script>
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import ThemeButton from "../components/ThemeButton.svelte";
  import VersionButton from "../components/VersionButton.svelte";
  import { data } from "../lib/data.svelte.js";
  import { isDevbox } from "../lib/desktops.svelte.js";
  import { listedServers } from "../lib/listed-servers.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";
  import { linkTo, page } from "../lib/page.svelte.js";
  import { followPlayers } from "../lib/players.svelte.js";
  import { refresh } from "../lib/refresh.js";
  import { screen } from "../lib/screen.svelte.js";
  import { isRunning } from "../lib/servers.svelte.js";
  import { logOut } from "../lib/service-worker.js";
  import { serverMessage } from "../lib/settings.svelte.js";
  import { priceText } from "../lib/text.js";
  import { startUpdate, update } from "../lib/update.svelte.js";
  import CardList from "./CardList.svelte";
  import Credit from "./Credit.svelte";
  import NewIcon from "./NewIcon.svelte";
  import { desktopCard, serverCard } from "./cards.js";

  let { version } = $props();

  const servers = $derived(listedServers().map(serverCard));
  const desktops = $derived(data.desktops.filter((desktop) => !isDevbox(desktop)).map(desktopCard));
  const devboxes = $derived(data.desktops.filter(isDevbox).map(desktopCard));
  // One part per kind of service. A new kind is one more line here.
  const kinds = $derived([
    { id: "servers", icon: "cube", name: "Servers", cards: servers, canAdd: true },
    { id: "desktops", icon: "monitor", name: "Desktops", cards: desktops },
    { id: "devboxes", icon: "code", name: "Devboxes", cards: devboxes },
  ]);

  const costs = $derived(
    [...servers, ...desktops, ...devboxes].map((card) => card.costs).filter((cost) => cost),
  );
  const sum = (numbers) => numbers.reduce((total, number) => total + number, 0);
  const costNow = $derived(
    priceText({ low: sum(costs.map((cost) => cost.low)), high: sum(costs.map((cost) => cost.high)) }),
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

<header>
  <span class="cube"><Icon name="cube" size={24} /></span>
  <strong data-comes-in>Cubby</strong>
  <span class="version"><VersionButton {version} /></span>
  <h1>Home</h1>
  <div class="money">
    {#if data.loaded}<Credit isOpen={page.name === "home"} {costNow} />{/if}
  </div>
  <HelpButton />
  <!-- Computers have these in the menu on the left. -->
  <a class="btn square only-phone" title="Move" aria-label="Move" href={linkTo.move()}><Icon name="move" /></a
  >
  <ThemeButton class="btn square only-phone" title="Theme" aria-label="Theme"
    ><Icon name="paint" /></ThemeButton
  >
  <button type="button" class="btn square only-phone" title="Log out" aria-label="Log out" onclick={logOut}
    ><Icon name="out" /></button
  >
</header>
<MessageLine message={serverMessage.current} />
{#if data.movedTo}
  <Notice kind="info" title="Your servers are on your new Cubby" text="They can't start here any more.">
    <a class="btn compact" href={data.movedTo}>Open it</a>
  </Notice>
{/if}
{#if data.needsNewIcon && !data.movedTo}<NewIcon />{/if}
{#if update.newest || update.work}
  <!-- Computers have it in the menu. -->
  <div class="new-version">
    <Notice
      kind="info"
      title={update.work ? "Updating Cubby" : `Cubby ${update.newest} is here`}
      text={update.work?.text}
      icon="save"
    >
      {#if update.work}
        <cube-draw key="update" to={update.work.part}></cube-draw>
      {:else}
        <button type="button" class="btn compact" onclick={startUpdate}>Update</button>
      {/if}
    </Notice>
  </div>
{/if}

<div class="kinds">
  {#if data.problem}
    <Notice kind="bad" title="Your servers could not be loaded" text={data.problem}>
      <button type="button" class="btn compact" onclick={refresh}>Try again</button>
    </Notice>
  {:else if data.loaded}
    {#each kinds as kind (kind.id)}
      {#if kind.cards.length || kind.canAdd}
        <section transition:openDown>
          <h2><Icon name={kind.icon} />{kind.name}</h2>
          <CardList cards={kind.cards} canAdd={kind.canAdd} />
        </section>
      {/if}
    {/each}
  {/if}
</div>

<style>
  header {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 42px;
  }
  .money {
    margin-left: auto;
  }
  header > :global(.help-button) {
    margin: 0;
  }
  .cube,
  strong,
  .version,
  .new-version {
    display: none;
  }
  header > :global(.only-phone) {
    display: none;
  }
  .kinds {
    display: flex;
    flex-direction: column;
    gap: 20px;
  }
  h2 {
    margin-bottom: 8px;
  }

  /* Phones have no menu on the left, so the name and those buttons are here. */
  @media (max-width: 760px) {
    .new-version {
      display: block;
    }
    header {
      flex-wrap: wrap;
      gap: 12px 10px;
      font-size: 18px;
    }
    h1 {
      position: absolute;
      opacity: 0;
      pointer-events: none;
    }
    .cube {
      display: grid;
      color: var(--accent);
    }
    .version {
      display: block;
      flex: 1;
      margin-left: -5px;
    }
    strong {
      display: block;
      font-weight: 700;
    }
    header > :global(.only-phone) {
      display: inline-flex;
    }
    .money {
      order: 1;
      flex: 1 0 100%;
    }
  }
</style>
