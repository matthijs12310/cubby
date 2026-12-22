<!-- All choices in the last step. Press one to change it. A row is {step, icon, label, value, note, experimental, isAddress}. -->
<script>
  import ExperimentalMark from "../../components/ExperimentalMark.svelte";
  import Icon from "../../components/Icon.svelte";
  import { wizard } from "../wizard.svelte.js";

  let { rows } = $props();
</script>

<div class="rows">
  {#each rows as { step, icon, label, value, note, experimental, isAddress }}
    <button type="button" class={{ "with-address": isAddress }} onclick={() => wizard.edit(step)}>
      <Icon name={icon} />
      <span class="dim">{label}</span>
      <span class={["value", { mono: isAddress }]}>
        {value}{#if experimental}<ExperimentalMark
            text={experimental === true ? undefined : experimental}
          />{/if}
        {#if note}<small>{note}</small>{/if}
      </span>
      <i class="arrow"></i>
    </button>
  {/each}
</div>

<style>
  .rows {
    overflow: hidden;
    border: 1px solid var(--line);
    border-radius: 13px;
  }
  .rows button {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    min-height: 50px;
    padding: 0 15px;
    transition: background-color 0.15s;
  }
  .rows button + button {
    border-top: 1px solid var(--line);
  }
  .rows button:hover {
    background: var(--card);
  }
  .rows button:focus-visible {
    outline-offset: -3px;
  }
  button > :global(.icon) {
    color: var(--dim);
  }
  .value {
    margin-left: auto;
    padding: 7px 0;
    font-weight: 600;
    text-align: right;
    overflow-wrap: anywhere;
  }
  .value.mono {
    font-size: 13.5px;
    font-weight: 500;
  }
  small {
    display: block;
    color: var(--dim);
    font-family: Onest, system-ui, sans-serif;
    font-size: 13.5px;
    font-weight: 500;
  }

  @media (max-width: 560px) {
    .rows .with-address {
      flex-wrap: wrap;
      gap: 2px 12px;
      padding: 9px 15px;
    }
    .with-address .arrow {
      margin-left: auto;
    }
    .value.mono {
      order: 1;
      width: 100%;
      margin: 0;
      padding: 0 0 0 30px;
      text-align: left;
    }
  }
</style>
