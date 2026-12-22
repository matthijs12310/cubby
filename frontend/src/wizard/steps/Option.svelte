<!-- One wide choice: an icon, a name, a line about it, and something on the right. With `onfile` it opens a file. -->
<script>
  import ExperimentalMark from "../../components/ExperimentalMark.svelte";
  import Icon from "../../components/Icon.svelte";

  let {
    icon,
    name,
    about = "",
    right = "",
    /** Why it is experimental, or true for the normal text. */
    experimental = false,
    isPicked,
    onclick = undefined,
    onfile = undefined,
  } = $props();

  const markText = $derived(experimental === true ? undefined : experimental);
</script>

{#snippet content()}
  <Icon name={icon} size={24} />
  <span class="words">
    <b
      >{name}{#if experimental}<ExperimentalMark text={markText} />{/if}</b
    >
    {#if about}<small class={{ "one-line": onfile }}>{about}</small>{/if}
  </span>
  {#if right}<span class="right">{right}</span>{/if}
{/snippet}

{#if onfile}
  <label class={["option", { picked: isPicked }]}>
    {@render content()}
    <input
      type="file"
      name="file"
      accept=".zip,application/zip"
      onchange={(event) => event.target.files[0] && onfile(event.target.files[0])}
    />
  </label>
{:else}
  <button type="button" class={["option", { picked: isPicked }]} aria-pressed={isPicked} {onclick}>
    {@render content()}
  </button>
{/if}

<style>
  .option {
    position: relative;
    display: flex;
    align-items: center;
    gap: 15px;
    width: 100%;
    min-height: 68px;
    padding: 10px 17px;
    text-align: left;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
    cursor: pointer;
    transition:
      border-color 0.15s,
      background-color 0.15s,
      transform 0.14s;
  }
  .option:hover {
    border-color: var(--dim);
  }
  .option:active {
    transform: scale(0.98);
  }
  .option:has(input:focus-visible) {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .picked,
  .picked:hover {
    background: var(--soft);
    border-color: var(--accent);
  }
  .picked > :global(.icon) {
    color: var(--accent);
  }
  .words {
    min-width: 0;
  }
  small {
    display: block;
    color: var(--dim);
    font-size: 13.5px;
    font-weight: 500;
  }
  .right {
    margin-left: auto;
    color: var(--dim);
  }
  input {
    position: absolute;
    width: 1px;
    opacity: 0;
    pointer-events: none;
  }

  @media (max-width: 560px) {
    :global(.kinds-of-server) .option {
      min-height: 58px;
      padding: 7px 14px;
    }
  }
</style>
