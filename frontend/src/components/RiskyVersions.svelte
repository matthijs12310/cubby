<!-- A warning with a switch: block the versions of Minecraft that are easy to abuse. Show it only when they could join. -->
<script>
  import { openDown } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";
  import Switch from "./Switch.svelte";

  let {
    /** Like "1.20.5 to 1.21.4", see riskyVersions() in other-versions.js. */
    versions,
    isAllowed,
    /** Gets true when they can join. */
    onchange,
  } = $props();
</script>

<label class={["risky", { allowed: isAllowed }]} transition:openDown>
  <Icon name={isAllowed ? "alert" : "lock"} size={19} />
  <span class="grow">
    <b>Block {versions}</b>
    <small>{isAllowed ? "Blocked is safer, these are easy to abuse" : "These are easy to abuse"}</small>
  </span>
  <Switch isOn={!isAllowed} onchange={(isBlocked) => onchange(!isBlocked)} />
</label>

<style>
  .risky {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 13px;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 11px;
    cursor: pointer;
    transition:
      background-color 0.2s,
      border-color 0.2s;
  }
  .risky > :global(.icon) {
    color: var(--accent);
  }
  .allowed {
    background: color-mix(in srgb, var(--warn) 9%, transparent);
    border-color: color-mix(in srgb, var(--warn) 55%, transparent);
  }
  .allowed > :global(.icon) {
    color: var(--warn);
  }
  b {
    display: block;
    font-weight: 600;
  }
  small {
    color: var(--dim);
    font-size: 13px;
    font-weight: 500;
  }
</style>
