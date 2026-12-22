<!-- In the bubble: are you sure? -->
<script>
  let { title, text = "", yes, no, close } = $props();
</script>

<b>{title}</b>
{#if text}<p class="dim small">{text}</p>{/if}
<div class="f">
  <button type="button" class="btn g" onclick={() => close(false)}>{no}</button>
  <button type="button" class="btn kill g" onclick={() => close(true)}>{yes}</button>
</div>
