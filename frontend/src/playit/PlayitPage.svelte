<!-- The addresses of playit.gg: which there are, and which server has which one. -->
<script>
  import Icon from "../components/Icon.svelte";
  import Notice from "../components/Notice.svelte";
  import Header from "../connections/Header.svelte";
  import { growIn, openDown } from "../lib/motion.svelte.js";
  import { followClaim, loadPlayit, playit, usedPlaces } from "../lib/playit.svelte.js";
  import Connect from "./Connect.svelte";
  import Connection from "./Connection.svelte";

  const LIMIT = {
    title: "Why is there a limit?",
    text: "playit.gg runs the addresses. Their free plan has 4 addresses and 2 groups, and Premium has more. Cubby can't change that.",
    link: "https://playit.gg/pricing",
    name: "Plans of playit.gg",
  };
  const FACTS = [
    ["send", "Send a friend the address once"],
    ["link", "It always stays the same"],
    ["lock", "One server per group can be on"],
  ];
  /** A free account has two groups, Premium ten. */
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
  <Header
    title="playit"
    used={usedPlaces()}
    places={playit.connections.length ? playit.places : 0}
    limit={LIMIT}
  />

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
    {#if playit.connections.length}
      <div class="facts" transition:openDown>
        {#each FACTS as [icon, text]}
          <div class="row fact"><span class="sign"><Icon name={icon} /></span><span>{text}</span></div>
        {/each}
      </div>
    {/if}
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
  .facts {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
  }
  .fact {
    gap: 12px;
    color: var(--dim);
  }
  .sign {
    display: grid;
    place-items: center;
    flex: none;
    width: 36px;
    height: 36px;
    color: var(--accent);
    background: var(--soft);
    border-radius: 10px;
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
    .facts {
      grid-template-columns: minmax(0, 1fr);
      gap: 10px;
    }
    /* As high as what is in it, and it can never be wider than the screen */
    .connections {
      flex: none;
      grid-template-columns: minmax(0, 1fr);
      gap: 12px;
    }
  }
</style>
