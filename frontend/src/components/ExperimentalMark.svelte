<!-- The flask: something that is still a test. What it means shows when you hover over it, or tap it on a phone. -->
<script>
  import Icon from "./Icon.svelte";

  let { text = "Nightly version, still experimental. It can crash or damage your world.", size = 16 } =
    $props();
</script>

<span class="experimental" role="img" aria-label={text} data-hint={text}><Icon name="flask" {size} /></span>
