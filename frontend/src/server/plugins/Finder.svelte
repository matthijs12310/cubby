<!-- Search on Modrinth. Only what works on the version of this server. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import Notice from "../../components/Notice.svelte";
  import Row from "../../components/Row.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { hasSteamMods, modPage } from "../../lib/minecraft.js";
  import { fadeIn, growIn, smoothSize } from "../../lib/motion.svelte.js";
  import { adding, finder, findPlugins, lastAdded } from "./plugins.svelte.js";

  let { server, message, oninstall } = $props();

  const isInstalled = (id) => data.serverFiles[server.id]?.plugins.some((plugin) => plugin.id === id);
  /** Only when there is nothing to look at in the meantime. */
  const isEmptyAndBusy = $derived(finder.isBusy && !finder.results.length);
  const inShort = new Intl.NumberFormat("en", { notation: "compact" });

  let list = $state();
  smoothSize(
    () => list,
    "height",
    () => [finder.round, finder.isBusy],
  );

  function search(event) {
    event.preventDefault();
    findPlugins(server.id);
  }
</script>

<div class="card column">
  <h2><Icon name="plus" />Add</h2>
  <form class="row" autocomplete="off" onsubmit={search}>
    <input
      type="search"
      class="field grow"
      maxlength="80"
      placeholder={hasSteamMods(server) ? "Search on Steam" : "Search Modrinth"}
      aria-label="Search plugins"
      bind:value={finder.text}
    />
    <button type="submit" class="btn square" aria-label="Search">
      {#if finder.isBusy}<Spinner />{:else}<Icon name="send" size={16} />{/if}
    </button>
  </form>
  <ul
    class={["list found", { old: finder.isBusy && finder.results.length, waiting: isEmptyAndBusy }]}
    bind:this={list}
  >
    {#if isEmptyAndBusy}
      <li class="loading" in:growIn out:fadeIn><cube-load size="28"></cube-load></li>
    {:else if finder.problem}
      <li class="problem">
        <Notice kind="bad" title="The search does not work now" text={finder.problem}>
          <button type="button" class="btn compact" onclick={() => findPlugins(server.id)}>Try again</button>
        </Notice>
      </li>
    {/if}
    {#key finder.round}
      {#each finder.results as plugin, index (plugin.id)}
        <li class="in-row" style:animation-delay="{Math.min(index, 14) * 35}ms">
          <Row message={message.for(plugin.id)}>
            <span class="grow" title={plugin.about}>
              <a href={modPage(server, plugin)} target="_blank" rel="noopener">{plugin.title}</a>
              <small>{plugin.about}</small>
            </span>
            <span class="dim small" title="Downloads">{inShort.format(plugin.downloads)}</span>
            {#if isInstalled(plugin.id)}
              <span class={["tag ok", { new: lastAdded.id === plugin.id }]} title="Installed">
                <Icon name="check" size={16} />
              </span>
            {:else if adding.has(plugin.id)}
              <span class="btn compact square working"><Spinner /></span>
            {:else}
              <button
                type="button"
                class="btn compact square"
                title="Install"
                aria-label="Install {plugin.title}"
                onclick={() => oninstall(plugin)}><Icon name="plus" size={16} /></button
              >
            {/if}
          </Row>
        </li>
      {/each}
    {/key}
  </ul>
</div>

<style>
  .in-row {
    animation: up 0.35s var(--ease) backwards;
  }

  .tag {
    padding: 2px 8px;
    border-radius: 6px;
    background: var(--soft);
    color: var(--accent);
    font-size: 13px;
  }

  .tag.ok {
    display: grid;
    place-items: center;
    flex: none;
    width: 34px;
    height: 34px;
    padding: 0;
    border-radius: 9px;
  }

  .tag.new {
    animation: pop 0.35s ease-out;
  }

  .found {
    position: relative;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
    gap: 2px 26px;
    transition: opacity 0.2s;
  }
  .old {
    opacity: 0.4;
    pointer-events: none;
  }
  .problem {
    grid-column: 1 / -1;
  }
  .waiting {
    min-height: 110px;
  }
  /* It takes no space, so the list has its real size at once when the cube goes away */
  .loading {
    position: absolute;
    inset: 0 0 auto;
    display: grid;
    place-items: center;
    height: 110px;
  }
  @media (max-width: 760px) {
    .found {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
