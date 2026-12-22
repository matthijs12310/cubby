<!-- A list to pick from. `options` is a list of [value, text]. -->
<script>
  let {
    value,
    options,
    /** Gets the value that is picked, and the list itself. */
    onpick,
    ...attributes
  } = $props();
</script>

<select {value} onchange={(event) => onpick(event.currentTarget.value, event.currentTarget)} {...attributes}>
  {#each options as [id, text] (id)}<option value={id}>{text}</option>{/each}
</select>
