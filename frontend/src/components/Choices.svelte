<!-- Buttons where one is picked. The green block slides to the picked one. -->
<script>
  import { followPicked } from "../lib/motion.svelte.js";

  let {
    /** A list of {id, title}. Everything else in it is for `option`. */
    options,
    /** The id of the picked one, or something else for none. */
    picked,
    onpick,
    label,
    disabled = false,
    /** Draws what is in a button. */
    option,
    class: className = "col",
  } = $props();
</script>

<div class={["choices", className]} role="group" aria-label={label}>
  <u class="blk" {@attach followPicked("[aria-pressed=true]", () => [picked, options.length])}></u>
  {#each options as choice (choice.id)}
    <button
      type="button"
      class="op"
      title={choice.title}
      aria-pressed={choice.id === picked}
      {disabled}
      onclick={() => onpick(choice)}
    >
      {@render option(choice)}
    </button>
  {/each}
</div>

<style>
  .choices {
    position: relative;
  }
  .op {
    position: relative;
    background: none;
  }
  .op[aria-pressed="true"] {
    background: none;
    border-color: transparent;
  }
</style>
