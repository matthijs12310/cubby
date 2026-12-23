<script>
  import MessageLine from "../../components/MessageLine.svelte";
  import ExperimentalMark from "../../components/ExperimentalMark.svelte";
  import { fadeIn, riseIn } from "../../lib/motion.svelte.js";
  import { isExperimental, versionsOf } from "../../lib/versions.svelte.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const known = $derived(versionsOf(form.kind));
  const others = $derived(known?.versions.filter((version) => version !== known.latest) ?? []);

  /** 1.21.11 -> 1.21 */
  const family = (version) => version.split(".").slice(0, 2).join(".");
  // The newest one of 1.21, of 1.20 and so on gets a button. The list starts with the newest.
  const newest = $derived(
    (known?.versions ?? [])
      .filter((version, index, all) => all.findIndex((other) => family(other) === family(version)) === index)
      .filter((version) => version !== known.latest),
  );
  const rest = $derived(others.filter((version) => !newest.includes(version)));

  const pick = (version) => wizard.pick("version", version);
</script>

<Title text="Which version?" />
<MessageLine message={form.errorAt("version")} />
<div class={["versions", { waiting: !known?.isComplete }]}>
  <div class="latest">
    <Option
      icon="star"
      name="Latest"
      about={known?.latest}
      experimental={isExperimental(form.kind, "latest")}
      isPicked={form.version === "latest"}
      onclick={() => pick("latest")}
    />
  </div>
  {#if !known?.isComplete}
    <div class="loading" out:fadeIn><cube-load size="32"></cube-load></div>
  {/if}
  {#each known?.isComplete ? newest : [] as version, index (version)}
    <button
      type="button"
      class="version"
      in:riseIn|global={index}
      aria-pressed={form.version === version}
      onclick={() => pick(version)}
    >
      {version}{#if isExperimental(form.kind, version)}<ExperimentalMark />{/if}
    </button>
  {/each}
</div>
{#if known?.isComplete && rest.length}
  <select
    name="version"
    aria-label="Another version"
    value={rest.includes(form.version) ? form.version : ""}
    onchange={(event) => pick(event.target.value)}
  >
    <option value="" disabled>Another version</option>
    {#each rest as version}
      <option value={version}>{version}{isExperimental(form.kind, version) ? " (experimental)" : ""}</option>
    {/each}
  </select>
{/if}

<style>
  .waiting {
    min-height: 230px;
  }
  /* It takes no space, so the step has its real size at once when the cube goes away */
  .loading {
    position: absolute;
    inset: 69px 0 auto;
    display: grid;
    place-items: center;
    height: 160px;
  }
  .versions {
    position: relative;
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(92px, 1fr));
    gap: 9px;
  }
  .latest {
    grid-column: 1 / -1;
  }
  .latest > :global(.option) {
    min-height: 60px;
  }
  .version {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    min-height: 48px;
    padding: 6px 10px;
    font-weight: 650;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
    transition:
      border-color 0.15s,
      background-color 0.15s,
      transform 0.14s;
  }
  .version:hover {
    border-color: var(--dim);
  }
  .version:active {
    transform: scale(0.98);
  }
  .version :global(.experimental) {
    margin-left: 0;
  }
  select {
    width: 100%;
    height: 48px;
  }
</style>
