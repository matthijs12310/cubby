<!-- The menu on the left. Phones have PhoneMenu. -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import ThemeButton from "../components/ThemeButton.svelte";
  import VersionButton from "../components/VersionButton.svelte";
  import { data } from "../lib/data.svelte.js";
  import { listedServers } from "../lib/listed-servers.svelte.js";
  import { growIn, openDown, placesIn, smoothSize } from "../lib/motion.svelte.js";
  import { iconOf, isDevbox } from "../lib/desktops.svelte.js";
  import { isAtConnections, linkTo, open, page } from "../lib/page.svelte.js";
  import { logOut } from "../lib/service-worker.js";
  import { statusColor } from "../lib/text.js";
  import { startUpdate, update } from "../lib/update.svelte.js";
  import { search } from "../search/search.svelte.js";
  import { wizard } from "../wizard/wizard.svelte.js";

  let { version } = $props();

  const servers = $derived(listedServers());

  let list = $state();
  const places = placesIn(() => list);
  $effect.pre(() => {
    servers;
    places.remember();
  });
  smoothSize(
    () => list,
    "height",
    () => servers.length,
  );

  const isOpen = (server) => (page.name === "minecraft" && page.serverId === server.id ? "page" : undefined);

  // With many services the open one can be out of sight.
  let services = $state();
  $effect(() => {
    [page.serverId, servers.length, data.desktops.length];
    const find = () => services.querySelector('[aria-current="page"]');
    const timer = setTimeout(() => find()?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 400); // the list grows first
    return () => clearTimeout(timer);
  });

  function openDraft(event, server) {
    event.preventDefault();
    wizard.open(server);
  }
</script>

{#snippet pageButton(name, icon, text, isHere = page.name === name)}
  <button
    type="button"
    class="it"
    data-comes-in
    aria-current={isHere ? "page" : undefined}
    onclick={() => page.name !== name && open(linkTo[name]())}
  >
    <Icon name={icon} /><span>{text}</span>
  </button>
{/snippet}

{#snippet desktops(title, list)}
  {#if list.length}
    <div class="title" data-comes-in>{title}</div>
    <div class="servers" data-comes-in>
      {#each list as desktop (desktop.id)}
        <a
          class="it"
          href={linkTo.desktop(desktop.id)}
          aria-current={page.name === "desktop" && page.serverId === desktop.id ? "page" : undefined}
        >
          <Icon name={iconOf(desktop)} /><span title={desktop.name}>{desktop.name}</span>
          <i class="dot {statusColor(desktop.state.status)}"></i>
        </a>
      {/each}
    </div>
  {/if}
{/snippet}

<nav class="side" aria-label="Main">
  <div class="brand">
    <Icon name="cube" size={26} /><strong data-comes-in>Cubby</strong><VersionButton
      {version}
      data-comes-in
    />
  </div>
  <button type="button" class="search" data-comes-in onclick={() => search.open()}>
    <Icon name="search" size={17} /><span>Search</span><kbd>/</kbd>
  </button>
  {@render pageButton("home", "home", "Home")}
  <button type="button" class="it" data-comes-in onclick={() => wizard.open()}>
    <Icon name="plus" /><span>New</span>
  </button>

  <div class="services" bind:this={services}>
    <div class="title" data-comes-in>Servers</div>
    <div class="servers" data-comes-in bind:this={list}>
      {#each servers as server (server.id)}
        <div in:growIn out:places.leave animate:places.move>
          {#if server.deleting}
            <span class="it deleting">
              <ServerIcon {server} /><span>{server.name}</span><i class="dot bad"></i><u class="sweep"></u>
            </span>
          {:else if server.draft}
            <a class="it" href="#home" onclick={(event) => openDraft(event, server)}>
              <ServerIcon {server} /><span>{server.name}</span><Icon name="gear" size={15} />
            </a>
          {:else}
            <a class="it" href={linkTo.server(server.id)} aria-current={isOpen(server)}>
              <ServerIcon {server} /><span title={server.name}>{server.name}</span>
              <i class="dot {statusColor(server.state.status)}"></i>
            </a>
          {/if}
        </div>
      {/each}
    </div>

    {@render desktops(
      "Desktops",
      data.desktops.filter((desktop) => !isDevbox(desktop)),
    )}
    {@render desktops("Devboxes", data.desktops.filter(isDevbox))}
  </div>
  <span class="grow"></span>
  {#if update.newest || update.work}
    <button
      type="button"
      class="it update"
      disabled={!!update.work}
      onclick={startUpdate}
      transition:openDown
    >
      {#if update.work}
        <cube-draw key="update" to={update.work.part}></cube-draw><FadingText text={update.work.text} />
      {:else}
        <Icon name="save" /><span>Update to {update.newest}</span>
      {/if}
    </button>
  {/if}
  {@render pageButton("connections", "link", "Connections", isAtConnections())}
  {@render pageButton("files", "folder", "Files")}
  {@render pageButton("move", "move", "Move")}
  <ThemeButton class="it dim" data-comes-in><Icon name="paint" /><span>Theme</span></ThemeButton>
  <button type="button" class="it dim" data-comes-in onclick={logOut}
    ><Icon name="out" /><span>Log out</span></button
  >
</nav>

<style>
  .side {
    flex: none;
    display: flex;
    flex-direction: column;
    gap: 4px;
    width: 248px;
    padding: 18px 12px;
    background: var(--side);
    border-right: 1px solid var(--line);
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 0 8px 14px;
    font-size: 18px;
  }
  .brand > :global(.icon) {
    color: var(--accent);
  }
  .search {
    flex: none;
    display: flex;
    align-items: center;
    gap: 11px;
    height: 40px;
    margin-bottom: 8px;
    padding: 0 9px 0 11px;
    color: var(--dim);
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 10px;
    transition:
      border-color 0.2s,
      color 0.2s,
      transform 0.14s;
  }
  .search:hover {
    color: var(--ink);
    border-color: var(--dim);
  }
  .search:active {
    transform: scale(0.98);
  }
  .search span {
    flex: 1;
    text-align: left;
  }
  kbd {
    display: grid;
    place-items: center;
    width: 22px;
    height: 22px;
    font: inherit;
    font-size: 13px;
    border: 1px solid var(--line);
    border-radius: 6px;
  }
  /* With many services only this part scrolls, so the pages under it are always there. */
  .services {
    flex: 0 1 auto;
    display: flex;
    flex-direction: column;
    gap: 4px;
    min-height: 90px;
    padding-bottom: 14px;
    overflow: hidden auto;
    /* It fades out at the end, so you see that there is more */
    mask-image: linear-gradient(#000 calc(100% - 26px), transparent);
  }
  .services :global(.it) {
    scroll-margin-bottom: 26px;
  }
  .services :focus-visible {
    outline-offset: -2px;
  }
  strong {
    font-weight: 700;
  }
  .brand > :global(button) {
    margin: -4px -4px -4px auto; /* as high as the name */
  }
  .side :global(.it) {
    flex: none;
    display: flex;
    align-items: center;
    gap: 11px;
    width: 100%;
    height: 42px;
    padding: 0 10px;
    border-radius: 9px;
    transition:
      background-color 0.15s,
      color 0.15s,
      transform 0.14s;
  }
  .side :global(.it span) {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .side :global(.it:hover) {
    background: var(--card);
  }
  .side :global(.it:active),
  .it[aria-current] {
    background: var(--soft);
  }
  .it[aria-current] {
    color: var(--accent);
  }
  .it.update {
    color: var(--accent);
  }
  .it.deleting {
    color: var(--stop);
  }
  .title {
    padding: 16px 10px 5px;
    color: var(--dim);
    font-size: 13px;
  }
  .servers {
    position: relative;
    flex: none;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  @media (max-width: 1100px) {
    .side {
      width: 200px;
    }
  }
  @media (max-width: 760px) {
    .side {
      display: none;
    }
  }
</style>
