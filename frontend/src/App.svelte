<!-- The whole page: the menu, the page that is open, and what can be on top of it. -->
<script>
  import Bubble from "./components/Bubble.svelte";
  import Hint from "./components/Hint.svelte";
  import ConnectionsPage from "./connections/ConnectionsPage.svelte";
  import { stopEgg } from "./easter-eggs.js";
  import FilesPage from "./files/FilesPage.svelte";
  import { help } from "./help/help.svelte.js";
  import Help from "./help/Help.svelte";
  import Home from "./home/Home.svelte";
  import { data, findServer, isReady } from "./lib/data.svelte.js";
  import { findDesktop } from "./lib/desktops.svelte.js";
  import { openOneByOne } from "./lib/motion.svelte.js";
  import { linkTo, open, page } from "./lib/page.svelte.js";
  import { refresh } from "./lib/refresh.js";
  import MovePage from "./move/MovePage.svelte";
  import Menu from "./menu/Menu.svelte";
  import PhoneMenu from "./menu/PhoneMenu.svelte";
  import PlayitPage from "./playit/PlayitPage.svelte";
  import RailwayPage from "./railway/RailwayPage.svelte";
  import Search from "./search/Search.svelte";
  import ServerPage from "./server/ServerPage.svelte";
  import DesktopPage from "./desktop/DesktopPage.svelte";
  import Wizard from "./wizard/Wizard.svelte";

  let { version } = $props();

  let main = $state();
  const server = $derived(page.name === "minecraft" ? findServer(page.serverId) : null);

  // An address without a server, or with one that is gone: the first server, or Home.
  $effect(() => {
    if (page.name !== "minecraft" || !data.areServersReal || isReady(server)) return;
    const first = data.servers.find(isReady);
    open(first && !page.serverId ? linkTo.server(first.id) : linkTo.home(), { replace: true });
  });

  const desktop = $derived(page.name === "desktop" ? findDesktop(page.serverId) : null);
  $effect(() => {
    if (page.name === "desktop" && data.areDesktopsReal && !desktop) open(linkTo.home(), { replace: true });
  });

  // Another page opens.
  let isFirst = true;
  $effect(() => {
    page.name;
    page.serverId;
    if (!isFirst) openOneByOne(main.querySelector(".view:not([hidden])"));
    isFirst = false;
  });
  let opened = page.name;
  $effect(() => {
    if (page.name === opened) return;
    opened = page.name;
    main.scrollTop = 0;
    refresh();
  });
  $effect(() => {
    help.pageName;
    stopEgg();
  });
</script>

<div class={["shell", { docked: server }]}>
  <Menu {version} />
  <main class="main" bind:this={main}>
    <!-- Home stays, so its numbers do not start at zero every time. -->
    <section class="view" hidden={page.name !== "home"}><Home {version} /></section>
    {#if page.name === "minecraft"}
      <section class="view">
        {#if isReady(server)}{#key server.id}<ServerPage {server} />{/key}{/if}
      </section>
    {:else if page.name === "files"}
      <section class="view"><FilesPage /></section>
    {:else if page.name === "playit"}
      <section class="view tall"><PlayitPage /></section>
    {:else if page.name === "railway"}
      <section class="view tall"><RailwayPage /></section>
    {:else if page.name === "connections"}
      <section class="view"><ConnectionsPage /></section>
    {:else if page.name === "move"}
      <section class="view tall"><MovePage /></section>
    {:else if page.name === "desktop"}
      <section class="view">
        {#if desktop}{#key desktop.id}<DesktopPage {desktop} />{/key}{/if}
      </section>
    {/if}
  </main>
  <Help />
  <PhoneMenu />
</div>
<Wizard />
<Search />
<Bubble />
<Hint />

<style>
  .shell {
    position: relative;
    display: flex;
    height: 100dvh;
    overflow: hidden;
  }
  /* The big cube is there first (lib/opening.js) */
  :global(.look) .shell {
    opacity: 0;
    pointer-events: none;
  }
  .main {
    flex: 1;
    padding: 20px 14px 20px 24px;
    overflow: auto;
    scrollbar-gutter: stable;
  }
  .tall {
    height: 100%;
  }
  @media (max-width: 760px) {
    .shell {
      display: block;
    }
    .main {
      height: 100%;
      padding: calc(14px + env(safe-area-inset-top)) 14px calc(84px + env(safe-area-inset-bottom));
    }
    /* The buttons of the server are above the menu */
    .docked .main {
      padding-bottom: calc(144px + env(safe-area-inset-bottom));
    }
  }
  /* An icon from before 2026-12-23 has the page under the clock, and then iOS says that it is less high than it is. */
  @media (max-width: 760px) and (display-mode: standalone) {
    .shell {
      height: min(100vh, calc(100dvh + env(safe-area-inset-top)));
    }
  }
</style>
