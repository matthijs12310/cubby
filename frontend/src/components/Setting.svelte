<!-- One line with a setting: an icon, its name, and at the end the switch or list. -->
<script>
  import Icon from "./Icon.svelte";

  let {
    icon = "",
    name,
    title = undefined,
    /** Something behind the name, like the flask. */
    mark = undefined,
    children,
  } = $props();
</script>

<label class="setting" {title}>
  {#if icon}<Icon name={icon} />{/if}<span>{name} {@render mark?.()}</span>{@render children()}
</label>
