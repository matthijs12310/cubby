<!-- The tabs above the page. Phones have them in the menu at the bottom. -->
<script>
  import Icon from "../components/Icon.svelte";
  import { data } from "../lib/data.svelte.js";
  import { followPicked } from "../lib/motion.svelte.js";
  import { linkTo, open } from "../lib/page.svelte.js";
  import { tabsOf, wantsToJoin } from "./tabs.js";

  let { server, tab } = $props();
  const tabs = $derived(tabsOf(server));
</script>

<div class="tabs" role="tablist" data-part="tabs">
  <u
    aria-hidden="true"
    {@attach followPicked("[aria-selected=true]", () => [tab, tabs.map(({ name }) => name).join()])}
  ></u>
  {#each tabs as { id, name, icon } (id)}
    <button
      type="button"
      role="tab"
      class={{ news: id === "players" && wantsToJoin(server, data.players[server.id]) }}
      data-tab={id}
      aria-selected={id === tab}
      onclick={() => id !== tab && open(linkTo.server(server.id, id))}
    >
      <Icon name={icon} size={17} /><span>{name}</span>
    </button>
  {/each}
</div>

<style>
  .tabs {
    position: relative;
    flex: none;
    display: flex;
    gap: 4px;
    overflow-x: auto;
    scrollbar-width: none;
  }
  u {
    position: absolute;
    left: 0;
    top: 0;
    border-radius: 9px;
    background: var(--soft);
  }
  button {
    position: relative;
    flex: none;
    display: flex;
    align-items: center;
    gap: 8px;
    height: 42px;
    padding: 0 13px;
    color: var(--dim);
    transition: color 0.2s;
  }
  button:hover {
    color: var(--ink);
  }
  [aria-selected="true"],
  [aria-selected="true"]:hover {
    color: var(--accent);
  }
  /* Someone wants to join */
  button::after {
    content: "";
    position: absolute;
    left: 24px;
    top: 9px;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--accent);
    transform: scale(0);
    transition: transform 0.28s var(--ease);
  }
  .news::after {
    transform: none;
  }
  @media (max-width: 1010px) {
    button {
      padding: 0 10px;
    }
    button > :global(.icon) {
      display: none;
    }
    button::after {
      left: auto;
      right: 3px;
    }
  }
  @media (max-width: 760px) {
    .tabs {
      display: none;
    }
  }
</style>
