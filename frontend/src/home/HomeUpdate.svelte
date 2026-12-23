<!-- Everything about an update of Cubby, for phones. Computers have it in the menu (menu/MenuUpdate.svelte). -->
<script>
  import Icon from "../components/Icon.svelte";
  import Notice from "../components/Notice.svelte";
  import { closeProblem, openSetupPage, startUpdate, update } from "../lib/update.svelte.js";
</script>

<div class="new-version">
  {#if update.problem}
    <Notice kind="bad" title="The update did not work" text={update.problem}>
      <div class="row">
        <button type="button" class="btn compact" onclick={startUpdate}>Try again</button>
        <button type="button" class="btn compact" onclick={openSetupPage}>Setup page</button>
        <button
          type="button"
          class="btn square compact"
          title="Close"
          aria-label="Close"
          onclick={closeProblem}><Icon name="x" size={16} /></button
        >
      </div>
    </Notice>
  {:else if update.justInstalled}
    <Notice kind="info" title="Updated to {update.justInstalled}" icon="check" />
  {:else if update.newest || update.work}
    <Notice
      kind="info"
      title={update.work ? "Updating Cubby" : `Cubby ${update.newest} is here`}
      text={update.work?.text}
      icon="save"
    >
      {#if update.work}
        <cube-draw key="update" to={update.work.part}></cube-draw>
      {:else}
        <button type="button" class="btn compact" onclick={startUpdate}>Update</button>
      {/if}
    </Notice>
  {/if}
</div>

<style>
  .new-version {
    display: none;
  }
  .row {
    gap: 8px;
  }
  @media (max-width: 760px) {
    .new-version:not(:empty) {
      display: block;
    }
  }
</style>
