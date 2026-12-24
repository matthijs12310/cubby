<!-- How long a server can be on: a time from the list, or your own number of minutes. -->
<script>
  import { tick } from "svelte";
  import Select from "../../components/Select.svelte";
  import { fadeIn } from "../../lib/motion.svelte.js";
  import { timeBetween } from "../../lib/text.js";

  let { hours, onpick } = $props();

  const LIST = [2, 4, 8, 12, 23];
  const OWN = "own";
  const LEAST = 3; // minutes. The room where players wait opens one minute before the end
  const MOST = 23 * 60;

  let isTyping = $state(false);
  let field = $state();
  const minutes = $derived(Math.round(hours * 60));
  const options = $derived([
    ...[...new Set([...LIST, hours])]
      .filter(Boolean)
      .sort((a, b) => a - b)
      .map((time) => [time, LIST.includes(time) ? `${time} h` : timeBetween(0, time * 3600)]),
    [OWN, "Other"],
  ]);

  async function pick(value) {
    isTyping = value === OWN;
    if (!isTyping) return onpick(Number(value));
    await tick();
    field.select();
  }

  /** Only when you are done typing: "3" is not what you want on the way to "31". */
  function save() {
    if (!isTyping) return;
    isTyping = false;
    const typed = Math.round(field.valueAsNumber);
    if (!typed || typed === minutes) return;
    onpick(Number((Math.min(MOST, Math.max(LEAST, typed)) / 60).toFixed(4)));
  }

  function key(event) {
    if (event.key === "Enter") save();
    if (event.key === "Escape") isTyping = false;
  }
</script>

{#if isTyping}
  <span class="own" in:fadeIn>
    <input
      bind:this={field}
      class="field"
      type="number"
      inputmode="numeric"
      min={LEAST}
      max={MOST}
      value={minutes}
      aria-label="Longest run in minutes"
      onblur={save}
      onkeydown={key}
    />
    min
  </span>
{:else}
  <Select value={hours} {options} onpick={pick} />
{/if}

<style>
  .own {
    display: flex;
    flex: none;
    margin-left: auto;
    align-items: center;
    gap: 8px;
  }
  input {
    width: 90px;
  }
</style>
