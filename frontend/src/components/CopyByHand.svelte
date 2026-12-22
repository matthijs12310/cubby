<!-- In the bubble: the browser may not copy, so you do it yourself. -->
<script>
  let { what, text } = $props();
</script>

<b>{what}</b><input class="field mono" readonly value={text} aria-label={what} />
