<!-- A line icon. The drawings are in web/index.html (#i-name). -->
<script>
  let { name, size = 18 } = $props();
</script>

<svg class="i" width={size} height={size} aria-hidden="true"><use href="#i-{name}" /></svg>
