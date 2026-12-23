<!-- A card with settings. -->
<script>
  import Icon from "../../components/Icon.svelte";

  let { icon, title, children } = $props();
</script>

<div class="card column">
  <h2><Icon name={icon} />{title}</h2>
  {@render children()}
</div>
