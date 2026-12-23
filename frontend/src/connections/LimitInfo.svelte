<!-- In the bubble: why there is a limit, and the page with the prices. -->
<script>
  let { title, text, link, name } = $props();
</script>

<b>{title}</b>
<p class="dim small">{text}</p>
<a class="btn compact" href={link} target="_blank" rel="noopener">{name}</a>

<style>
  p {
    margin: 8px 0 14px;
    line-height: 1.5;
  }
</style>
