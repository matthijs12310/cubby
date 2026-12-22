<!-- One line in a list. It can fill up while it is made, or have the red light while it is deleted. -->
<script>
  import Fill from "./Fill.svelte";
  import MessageLine from "./MessageLine.svelte";

  let {
    /** {part, isDone}, or null */
    fill = null,
    isDeleting = false,
    /** {text, isError}, shows under the line. */
    message = null,
    children,
  } = $props();
</script>

<div class={["list-row", { deleting: isDeleting, filling: fill }]} inert={isDeleting}>
  {#if fill}<Fill {...fill} />{/if}
  {@render children()}
  {#if isDeleting}<u class="sweep"></u>{/if}
</div>
<MessageLine {message} />

<style>
  .list-row {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 46px;
  }
  .filling,
  .deleting {
    position: relative;
    overflow: hidden;
    border-radius: 10px;
  }
  .filling > :global(:not(.fill)) {
    position: relative;
  }
  .filling > :global(.fill) {
    position: absolute;
    inset: 0;
    pointer-events: none;
  }
  .list-row + :global(.message) {
    padding-bottom: 10px;
  }
</style>
