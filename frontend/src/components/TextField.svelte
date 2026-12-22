<!-- A field that saves while you type. What you type stays as it is until you leave the field, also when Modal gives back
     something else. -->
<script>
  let {
    value,
    /** Gets the text, or a number for type="number". */
    onchange,
    type = "text",
    class: className = "field",
    ...attributes
  } = $props();

  let typed = $state(null);

  function changed(event) {
    typed = event.currentTarget.value;
    if (type !== "number") onchange(typed);
    else if (typed !== "") onchange(Number(typed));
  }
</script>

<input
  {type}
  class={className}
  value={typed ?? value ?? ""}
  oninput={changed}
  onblur={() => (typed = null)}
  {...attributes}
/>
