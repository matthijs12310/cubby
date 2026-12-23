<!-- The top of the pages of playit and Railway: back, how much of the account is in use, and why there is a limit. -->
<script>
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import { openBubble } from "../lib/bubble.svelte.js";
  import { popIn } from "../lib/motion.svelte.js";
  import { linkTo } from "../lib/page.svelte.js";
  import LimitInfo from "./LimitInfo.svelte";

  let {
    title,
    /** 0 places: it is not connected, so it shows nothing. */
    used,
    places,
    /** {title, text, link, name}, see LimitInfo */
    limit,
  } = $props();
</script>

<header class="row">
  <a class="btn square" href={linkTo.connections()} title="Connections" aria-label="Back to Connections"
    ><Icon name="undo" /></a
  >
  <h1>{title}</h1>
  {#if places}
    <div class="row usage" in:popIn>
      <span class="places" title="Addresses in use">
        {#if places <= 4}
          <span class="pips" aria-hidden="true">
            {#each { length: places } as _, index}<i class={{ on: index < used }}></i>{/each}
          </span>
        {/if}
        {used} of {places}
      </span>
      <button
        type="button"
        class="why"
        title="Why is there a limit?"
        aria-label="Why is there a limit?"
        onclick={(event) => openBubble(event.currentTarget, LimitInfo, limit)}>?</button
      >
    </div>
  {/if}
  <span class="grow"></span>
  <HelpButton />
</header>

<style>
  .usage {
    gap: 6px;
  }
  .places {
    display: flex;
    align-items: center;
    gap: 9px;
    height: 34px;
    padding: 0 12px;
    font-size: 14px;
    white-space: nowrap;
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
  .why {
    position: relative;
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    color: var(--dim);
    font-size: 14px;
    border: 1px solid var(--line);
    border-radius: 50%;
    transition:
      color 0.15s,
      border-color 0.15s,
      transform 0.14s;
  }
  /* A bigger place to tap */
  .why::after {
    content: "";
    position: absolute;
    inset: -5px;
  }
  .why:hover {
    color: var(--ink);
    border-color: var(--dim);
  }
  .why:active {
    transform: scale(0.93);
  }
  @media (max-width: 760px) {
    .pips i {
      width: 9px;
    }
    .places {
      padding: 0 9px;
    }
  }
</style>
