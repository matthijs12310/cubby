<!-- A button that takes a moment. Its icon is the busy cube, and then a check mark. -->
<script>
  import { openSideways, swapIn } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";
  import Spinner from "./Spinner.svelte";

  let {
    icon = "",
    /** A Message. An error shows in there, at `at`. */
    message,
    at = "",
    /** What it does. It gets the button and a function `busy()`, to call when the work begins, so it can ask something
        first. It gives false when you do not want it after all. */
    onclick,
    class: className = "",
    children,
    ...attributes
  } = $props();

  let step = $state("");

  async function press(event) {
    if (step === "busy") return;
    try {
      const isDone = await onclick(event.currentTarget, () => (step = "busy"));
      if (isDone === false) return void (step = "");
      step = "done";
      setTimeout(() => step === "done" && (step = ""), 1600);
    } catch (error) {
      step = "";
      message.error(error.message, { at });
    }
  }
</script>

<button
  type="button"
  class={["btn", className, { working: step === "busy" }]}
  onclick={press}
  {...attributes}
>
  {#if step || icon}
    <span class="button-icon" transition:openSideways>
      {#key step}
        <span in:swapIn>
          {#if step === "busy"}<Spinner />
          {:else if step === "done"}<span class="tick"><Icon name="check" size={16} /></span>
          {:else}<Icon name={icon} size={16} />{/if}
        </span>
      {/key}
    </span>
  {/if}{@render children?.()}
</button>
