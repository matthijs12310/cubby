<!-- What the move costs. Cubby counts the files first, and that takes a few seconds: until then there is a cube. The box
     has the size of the answer from the start, so nothing on the page moves. -->
<script>
  import Icon from "../components/Icon.svelte";
  import RollingNumber from "../components/RollingNumber.svelte";
  import Spinner from "../components/Spinner.svelte";
  import { fadeAway, fadeIn } from "../lib/motion.svelte.js";
  import { costOfMove, move } from "../lib/move.svelte.js";
  import { dollars, fileSize } from "../lib/text.js";

  const isCounting = $derived(move.size === null && move.isCounting);
  const size = $derived(move.size ?? 1e10); // when it could not count: an example
  const what = $derived((move.size === null && !isCounting ? "" : "your ") + fileSize(size));
</script>

<span class="cost"
  ><span class="stack">
    {#if isCounting}
      <span class="counting" out:fadeAway><Spinner />Calculating the costs</span>
    {/if}
    {#key isCounting}
      <span class="answer" class:hidden={isCounting} aria-hidden={isCounting} in:fadeIn>
        <Icon name="wallet" size={18} />
        <span
          >Costs about <RollingNumber text={dollars(costOfMove(size))} /> for {what}. Keep that left here.</span
        >
      </span>
    {/key}
  </span></span
>

<style>
  .stack {
    display: grid;
  }
  .stack > span {
    grid-area: 1 / 1;
    display: flex;
    align-items: center;
    gap: 9px;
  }
  .stack > .counting {
    justify-content: center;
    color: var(--dim);
  }
  .hidden {
    visibility: hidden;
  }
  .stack :global(.big) {
    font: inherit;
  }
</style>
