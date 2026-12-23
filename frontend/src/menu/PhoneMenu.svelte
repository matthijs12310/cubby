<!-- The menu at the bottom of a phone. With a server open it has the tabs of that server, and its buttons above
     them. -->
<script>
  import Icon from "../components/Icon.svelte";
  import { data, findServer } from "../lib/data.svelte.js";
  import { followPicked, openDown } from "../lib/motion.svelte.js";
  import { isAtConnections, linkTo, open, page } from "../lib/page.svelte.js";
  import { screen } from "../lib/screen.svelte.js";
  import { search } from "../search/search.svelte.js";
  import ServerDock from "../server/ServerDock.svelte";
  import { currentTab, tabsOf, wantsToJoin } from "../server/tabs.js";
  import { wizard } from "../wizard/wizard.svelte.js";

  const server = $derived(page.name === "minecraft" ? findServer(page.serverId) : null);

  const buttons = $derived.by(() => {
    if (server) {
      const tab = currentTab(server, page.tab);
      return tabsOf(server).map(({ id, name, icon }) => ({
        id,
        name,
        icon,
        isCurrent: id === tab,
        hasNews: id === "players" && wantsToJoin(server, data.players[server.id]),
        press: () => id !== tab && open(linkTo.server(server.id, id)),
      }));
    }
    const pageButton = (id, name, icon) => ({
      id,
      name,
      icon,
      isCurrent: page.name === id,
      press: () => page.name !== id && open(linkTo[id]()),
    });
    return [
      pageButton("home", "Home", "home"),
      { id: "new", name: "New", icon: "plus", press: () => wizard.open() },
      { id: "search", name: "Search", icon: "search", press: () => search.open() },
      { ...pageButton("connections", "Connect", "link"), isCurrent: isAtConnections() },
      pageButton("files", "Files", "folder"),
    ];
  });
  const current = $derived(buttons.find((button) => button.isCurrent)?.id);
</script>

<nav class="phone-menu" aria-label="Phone menu">
  {#if server && screen.isPhone}<div transition:openDown><ServerDock {server} /></div>{/if}
  <div class="places">
    <u {@attach followPicked("[aria-current]", () => [current, buttons.length])}></u>
    {#key !!server}
      <div class={["buttons", { many: buttons.length > 6 }]}>
        {#each buttons as { id, name, icon, isCurrent, hasNews, press }, index (id)}
          <button
            type="button"
            class={{ news: hasNews }}
            style:--delay="{index * 30}ms"
            aria-current={isCurrent ? "page" : undefined}
            onclick={press}
          >
            <Icon name={icon} size={21} /><span>{name}</span>
          </button>
        {/each}
      </div>
    {/key}
  </div>
</nav>

<style>
  .phone-menu {
    display: none;
  }
  @media (max-width: 760px) {
    .phone-menu {
      position: fixed;
      inset: auto 0 0 0;
      z-index: 5;
      display: block;
      padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
      background: var(--side);
      border-top: 1px solid var(--line);
    }
    .places {
      position: relative;
    }
    .buttons {
      display: flex;
      gap: 4px;
    }
    u {
      position: absolute;
      left: 0;
      top: 0;
      border-radius: 12px;
      background: var(--soft);
    }
    .buttons button {
      position: relative;
      flex: 1;
      display: grid;
      place-items: center;
      align-content: center;
      gap: 3px;
      height: 52px;
      color: var(--dim);
      font-size: 12px;
      border-radius: 12px;
      transition:
        transform 0.14s,
        color 0.28s;
      animation: rise 0.26s var(--ease) var(--delay) backwards;
    }
    /* Seven tabs next to each other */
    .many {
      gap: 0;
      margin: 0 -4px;
    }
    .many button {
      font-size: 11px;
    }
    .buttons button:active {
      transform: scale(0.93);
    }
    .buttons [aria-current] {
      color: var(--accent);
    }
    /* Someone wants to join */
    .buttons button::after {
      content: "";
      position: absolute;
      left: calc(50% + 7px);
      top: 6px;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--accent);
      transform: scale(0);
      transition: transform 0.28s var(--ease);
    }
    .buttons .news::after {
      transform: none;
    }
  }
  /* From the home screen: at the end of the page, see App.svelte */
  @media (max-width: 760px) and (display-mode: standalone) {
    .phone-menu {
      position: absolute;
    }
  }
  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(10px);
    }
  }
</style>
