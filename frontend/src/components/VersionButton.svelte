<!-- The version of Cubby. Press it to look for a newer one. When there is one, the page shows Update. -->
<script>
  import { wait } from "../lib/api.js";
  import { fadeIn } from "../lib/motion.svelte.js";
  import { lookNow, update } from "../lib/update.svelte.js";
  import Spinner from "./Spinner.svelte";

  const SHOW_MS = 2500;

  let { version, ...attributes } = $props();

  /** What it says in place of the version. */
  let answer = $state("");
  let isLooking = $state(false);

  async function look() {
    if (isLooking || answer || update.work) return;
    isLooking = true;
    try {
      const [isThere] = await Promise.all([lookNow(), wait(500)]); // else it only blinks
      answer = isThere ? "" : "Newest";
    } catch {
      answer = "No answer";
    }
    isLooking = false;
    await wait(SHOW_MS);
    answer = "";
  }
</script>

<button
  type="button"
  title="Look for an update"
  aria-label="Cubby {version}. Look for an update"
  onclick={look}
  {...attributes}
>
  {#key isLooking || answer}
    <span class={{ good: answer === "Newest" }} aria-live="polite" in:fadeIn
      >{#if isLooking}<Spinner />{:else}{answer || version}{/if}</span
    >
  {/key}
</button>

<style>
  button {
    display: grid;
    place-items: center end;
    min-width: 44px;
    height: 32px;
    padding: 0 8px;
    color: var(--dim);
    font-size: 13px;
    font-weight: 400;
    white-space: nowrap;
    border-radius: 8px;
    transition: color 0.2s;
  }
  button:hover {
    color: var(--ink);
    background: var(--card);
  }
  .good {
    color: var(--accent);
  }
</style>
