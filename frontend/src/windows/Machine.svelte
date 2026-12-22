<!-- How big the next Windows is, when it stops, and what it keeps. -->
<script>
  import Choices from "../components/Choices.svelte";
  import Icon from "../components/Icon.svelte";
  import Pane from "../components/Pane.svelte";
  import Select from "../components/Select.svelte";
  import Setting from "../components/Setting.svelte";
  import Switch from "../components/Switch.svelte";
  import { data } from "../lib/data.svelte.js";
  import { isOff } from "../lib/power.js";
  import { priceText } from "../lib/text.js";
  import { changeWindowsSettings, pickWindowsSize, windowsSettings } from "../lib/windows.svelte.js";

  let { windows } = $props();

  const isLocked = $derived(!isOff(windows.status));
  const sizes = $derived(Object.entries(windows.sizes ?? {}).map(([id, size]) => ({ id, ...size })));

  const IDLE = [
    ["10", "10 min"],
    ["15", "15 min"],
    ["30", "30 min"],
    ["60", "1 hour"],
    ["0", "Never"],
  ];
  const LONGEST = [
    ["2", "2 h"],
    ["4", "4 h"],
    ["8", "8 h"],
    ["23", "23 h"],
  ];

  /** Saved memory only works on machines in the US. */
  const place = $derived.by(() => {
    const region = windows.region || "";
    if (windowsSettings.keepApps || region.startsWith("us")) return "the US";
    return region.startsWith("eu") ? "Europe" : region;
  });
</script>

<div class="card column">
  <Choices
    label="Size"
    options={sizes}
    picked={data.windowsSize}
    disabled={isLocked}
    onpick={({ id }) => pickWindowsSize(id)}
  >
    {#snippet option(size)}<b>{size.label}</b><span class="dim">{priceText(size.cost_hour)}</span>{/snippet}
  </Choices>
  <Setting icon="moon" name="Stop unused">
    <Select
      value={windowsSettings.idleMinutes}
      options={IDLE}
      onpick={(idleMinutes) => changeWindowsSettings({ idleMinutes })}
    />
  </Setting>
  <Setting icon="clock" name="Longest run">
    <Select
      value={windowsSettings.maxHours}
      options={LONGEST}
      onpick={(maxHours) => changeWindowsSettings({ maxHours })}
    />
  </Setting>
  <Setting icon="save" name="Keep my files">
    <Switch
      isOn={windowsSettings.keepFiles}
      disabled={isLocked}
      onchange={(keepFiles) => changeWindowsSettings({ keepFiles })}
    />
  </Setting>
  <Setting icon="bolt" name="Keep apps open" title="Saves the memory too, for 7 days. Runs in US East.">
    <Switch
      isOn={windowsSettings.keepApps}
      disabled={isLocked}
      onchange={(keepApps) => changeWindowsSettings({ keepApps })}
    />
  </Setting>
  <Pane class="dim small effect" position={windowsSettings.keepApps ? 1 : 0}>
    <div class="facts">
      {#if windowsSettings.keepApps}
        <span class="row"><Icon name="play" size={14} />Starts faster</span>
      {:else}
        <span class="row"><Icon name="x" size={14} />Apps close when it stops</span>
      {/if}
      {#if place}<span class="row"><Icon name="eye" size={14} />Runs in {place}</span>{/if}
    </div>
  </Pane>
</div>

<style>
  .card > :global(.effect) {
    margin-top: -8px;
  }
  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
    padding: 0 0 2px 28px;
  }
  .facts .row {
    gap: 6px;
  }
</style>
