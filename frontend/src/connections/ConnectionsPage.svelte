<!-- The accounts outside of Modal that Cubby can use. Each one has a page of its own. -->
<script>
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import { fadeIn } from "../lib/motion.svelte.js";
  import { linkTo } from "../lib/page.svelte.js";
  import { loadPlayit, playit, usedPlaces } from "../lib/playit.svelte.js";
  import { loadRailway, railway } from "../lib/railway.svelte.js";

  loadPlayit();
  loadRailway();

  const accounts = $derived([
    {
      name: "playit.gg",
      icon: "link",
      adds: "Addresses that never change",
      href: linkTo.playit(),
      isLoaded: playit.loaded,
      use: playit.connections.length ? `${usedPlaces()} of ${playit.places} used` : "",
    },
    {
      name: "Railway",
      icon: "bolt",
      adds: "Joining a server starts it",
      href: linkTo.railway(),
      isLoaded: railway.loaded,
      use: railway.connected ? `${railway.used} of ${railway.places} used` : "",
    },
  ]);
</script>

<header class="row">
  <h1>Connections</h1>
  <span class="grow"></span>
  <HelpButton />
</header>

<div class="accounts">
  {#each accounts as { name, icon, adds, href, isLoaded, use } (name)}
    <a class="card" {href}>
      <span class="sign"><Icon name={icon} size={24} /></span>
      <span class="words">
        <b>{name}</b>
        <span class="dim">{adds}</span>
        <span class="dim small use"
          >{#if isLoaded}<span in:fadeIn>{use || "Not connected"}</span>{/if}</span
        >
      </span>
      <svg class="icon" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"
        ><path d="M9 5l7 7-7 7" /></svg
      >
    </a>
  {/each}
</div>

<style>
  .accounts {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(360px, 100%), 1fr));
    gap: 16px;
    margin-top: 18px;
  }
  .card {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 26px 22px;
    transition:
      border-color 0.2s,
      transform 0.14s;
  }
  .card:hover {
    border-color: var(--accent);
  }
  .card:active {
    transform: scale(0.99);
  }
  .sign {
    display: grid;
    place-items: center;
    flex: none;
    width: 48px;
    height: 48px;
    color: var(--accent);
    background: var(--soft);
    border-radius: 13px;
  }
  .words {
    flex: 1;
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    column-gap: 14px;
  }
  .words b {
    font-size: 19px;
  }
  .use {
    grid-area: 1 / 2 / 3 / 3;
    white-space: nowrap;
  }
  .card > .icon {
    color: var(--dim);
  }
  @media (max-width: 760px) {
    .accounts {
      gap: 12px;
    }
    .card {
      padding: 18px 16px;
    }
    .words {
      grid-template-columns: minmax(0, 1fr);
      row-gap: 2px;
    }
    .use {
      grid-area: auto;
      min-height: 20px;
    }
  }
</style>
