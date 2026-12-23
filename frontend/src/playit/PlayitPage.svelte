<!-- The addresses of playit.gg: which there are, and which server has which one. -->
<script>
  import HelpButton from "../components/HelpButton.svelte";
  import Notice from "../components/Notice.svelte";
  import { growIn } from "../lib/motion.svelte.js";
  import { followClaim, loadPlayit, playit } from "../lib/playit.svelte.js";
  import Connect from "./Connect.svelte";
  import Connection from "./Connection.svelte";

  const used = $derived(playit.connections.reduce((sum, { addresses }) => sum + addresses.length, 0));
  /** A free account has two connections, Premium ten. */
  const canAddMore = $derived(playit.connections.length < (playit.premium ? 10 : 2));

  loadPlayit();
  // Also after a refresh, while you were connecting.
  const isWaiting = $derived(playit.claim.step === "waiting");
  let isFirst = true;
  $effect(() => {
    if (!isWaiting && !isFirst) return;
    isFirst = false;
    return followClaim();
  });
</script>

<div class="page">
  <header class="row">
    <h1>playit</h1>
    {#if playit.connections.length}
      <span class="places" title="Addresses in use">
        {#if playit.places <= 4}
          <span class="pips" aria-hidden="true">
            {#each { length: playit.places } as _, index}<i class={{ on: index < used }}></i>{/each}
          </span>
        {/if}
        {used} of {playit.places}
      </span>
    {/if}
    <span class="grow"></span>
    <HelpButton />
  </header>

  {#if playit.agentLeft}
    <Notice
      title="Now delete its agent on playit.gg"
      text="Cubby can't do that for you. Until then it keeps its place in your account."
    >
      <a class="btn compact" href="https://playit.gg/account/agents" target="_blank" rel="noopener"
        >Open agents</a
      >
    </Notice>
  {/if}
  {#if !playit.loaded}
    <div class="middle">
      {#if playit.problem}
        <Notice kind="bad" title="Your addresses could not be loaded" text={playit.problem}>
          <button type="button" class="btn compact" onclick={loadPlayit}>Try again</button>
        </Notice>
      {:else}<cube-load></cube-load>{/if}
    </div>
  {:else}
    <div class="connections">
      {#each playit.connections as connection, index (connection.id)}
        <div in:growIn><Connection {connection} number={index + 1} /></div>
      {/each}
      {#if canAddMore}
        <div in:growIn><Connect isFirst={!playit.connections.length} /></div>
      {/if}
    </div>
  {/if}
</div>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-height: 100%;
  }
  .places {
    display: flex;
    align-items: center;
    gap: 9px;
    height: 34px;
    padding: 0 12px;
    font-size: 14px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 9px;
  }
  .pips {
    display: flex;
    gap: 5px;
  }
  .pips i {
    width: 20px;
    height: 7px;
    border-radius: 4px;
    background: var(--line);
    transition: background-color 0.3s;
  }
  .pips .on {
    background: var(--accent);
  }
  .middle {
    flex: 1;
    display: grid;
    place-items: center;
  }
  .connections {
    flex: 1;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(380px, 100%), 1fr));
    gap: 16px;
  }
  .connections > div {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }
  @media (max-width: 760px) {
    .pips i {
      width: 12px;
    }
    /* As high as what is in it, and it can never be wider than the screen */
    .connections {
      flex: none;
      grid-template-columns: minmax(0, 1fr);
      gap: 12px;
    }
  }
</style>
