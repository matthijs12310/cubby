<!-- In the bubble: are you sure? -->
<script>
  /** `isSafe`: a normal question, so no red button. */
  let { title, text = "", yes, no, isSafe = false, close } = $props();
</script>

<b>{title}</b>
{#if text}<p class="dim small">{text}</p>{/if}
<div class="row">
  <button type="button" class="btn grow" onclick={() => close(false)}>{no}</button>
  <button type="button" class={["btn grow", isSafe ? "primary" : "kill"]} onclick={() => close(true)}
    >{yes}</button
  >
</div>

<style>
  .btn.kill {
    background: var(--stop);
    border-color: var(--stop);
    color: var(--on-stop);
    font-weight: 650;
  }
</style>
