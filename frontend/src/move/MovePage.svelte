<!-- Moving everything to another Modal account: from here, or to here. -->
<script>
  import HelpButton from "../components/HelpButton.svelte";
  import Notice from "../components/Notice.svelte";
  import { followMove, loadMove, move } from "../lib/move.svelte.js";
  import FromHere from "./FromHere.svelte";
  import ToHere from "./ToHere.svelte";

  $effect(() => followMove());
</script>

<div class="page">
  <header class="row">
    <h1>Move</h1>
    <span class="grow"></span>
    <HelpButton />
  </header>

  {#if move.loaded}
    <div class="sides">
      <section class="card"><FromHere /></section>
      <section class="card"><ToHere /></section>
    </div>
  {:else}
    <div class="middle">
      {#if move.problem}
        <Notice kind="bad" title="This page could not be loaded" text={move.problem}>
          <button type="button" class="btn compact" onclick={loadMove}>Try again</button>
        </Notice>
      {:else}<cube-load></cube-load>{/if}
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
  .middle {
    flex: 1;
    display: grid;
    place-items: center;
  }
  .sides {
    flex: 1;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }
  .sides > .card {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: center;
    padding: 24px;
  }
  /* What both sides look like */
  .sides :global(.stage) {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: center;
    gap: 10px;
    text-align: center;
  }
  .sides :global(.stage > .icon) {
    color: var(--accent);
  }
  .sides :global(.stage > .big) {
    font-size: 20px;
  }
  .sides :global(.cost) {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 9px 14px;
    font-size: 14px;
    text-align: left;
    background: var(--field);
    border-radius: 9px;
  }
  .sides :global(.stage > .btn),
  .sides :global(.stage > .row) {
    margin-top: 10px;
  }
  @media (max-width: 760px) {
    .sides {
      flex: none;
      grid-template-columns: minmax(0, 1fr);
      gap: 12px;
    }
    .sides > .card {
      min-height: 230px;
      padding: 18px 14px;
    }
  }
</style>
