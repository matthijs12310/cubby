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
    class: className = "column",
  } = $props();
</script>

<div class={["choices", className]} role="group" aria-label={label}>
  <u class="picked-block" {@attach followPicked("[aria-pressed=true]", () => [picked, options.length])}></u>
  {#each options as choice (choice.id)}
    <button
      type="button"
      class="choice"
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
  .picked-block {
    position: absolute;
    left: 0;
    top: 0;
    border: 1px solid var(--accent);
    background: var(--soft);
    border-radius: 11px;
    opacity: 0;
    pointer-events: none;
  }

  .choices {
    position: relative;
  }
  .choice {
    position: relative;
    background: none;
  }
  .choice[aria-pressed="true"] {
    background: none;
    border-color: transparent;
  }
</style>
