<!-- Its name, how big it is, when it stops, and what it keeps. -->
<script>
  import Choices from "../components/Choices.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Pane from "../components/Pane.svelte";
  import Select from "../components/Select.svelte";
  import Setting from "../components/Setting.svelte";
  import Switch from "../components/Switch.svelte";
  import TextField from "../components/TextField.svelte";
  import { data } from "../lib/data.svelte.js";
  import { isOff } from "../lib/power.js";
  import { priceText } from "../lib/text.js";
  import { changeDesktop, isDevbox, systemOf } from "../lib/desktops.svelte.js";
  import { Message } from "../lib/message.svelte.js";

  let { desktop } = $props();

  const message = new Message();
  const change = (settings) =>
    changeDesktop(desktop.id, settings).catch((error) => message.error(error.message));

  let renameTimer;
  function rename(name) {
    clearTimeout(renameTimer);
    if (!name.trim()) return message.error("Give it a name", { stays: true });
    message.clear();
    renameTimer = setTimeout(() => change({ name: name.trim() }), 700);
  }

  const isLocked = $derived(!isOff(desktop.state.status));
  const sizes = $derived(systemOf(desktop.system)?.sizes ?? []);

  const withExtra = (id, isOn) => {
    const others = (desktop.extras ?? []).filter((one) => one !== id);
    return isOn ? [...others, id] : others;
  };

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
    const region = data.region || "";
    if (desktop.keep_apps || region.startsWith("us")) return "the US";
    return region.startsWith("eu") ? "Europe" : region;
  });
</script>

<div class="card column">
  <TextField value={desktop.name} maxlength="40" aria-label="Name" onchange={rename} />
  <MessageLine message={message.current} />
  <Choices
    label="Size"
    options={sizes}
    picked={desktop.size}
    disabled={isLocked}
    onpick={({ id }) => change({ size: id })}
  >
    {#snippet option(size)}<b>{size.label}</b><span class="dim">{priceText(size.cost_hour)}</span>{/snippet}
  </Choices>
  <Setting icon="moon" name="Stop unused">
    <Select
      value={String(desktop.idle_min)}
      options={IDLE}
      onpick={(minutes) => change({ idle_min: Number(minutes) })}
    />
  </Setting>
  <Setting icon="clock" name="Longest run">
    <Select
      value={String(desktop.max_hours)}
      options={LONGEST}
      onpick={(hours) => change({ max_hours: Number(hours) })}
    />
  </Setting>
  <Setting icon="archive" name={isDevbox(desktop) ? "Keep everything" : "Keep my files"}>
    <Switch isOn={desktop.keep_files} disabled={isLocked} onchange={(isOn) => change({ keep_files: isOn })} />
  </Setting>
  {#if desktop.system === "windows"}
    <Setting icon="monitor" name="Keep apps open" title="Saves the memory too, for 7 days. Runs in US East.">
      <Switch isOn={desktop.keep_apps} disabled={isLocked} onchange={(isOn) => change({ keep_apps: isOn })} />
    </Setting>
  {/if}
  {#each systemOf(desktop.system)?.extras ?? [] as { id, name }}
    <Setting icon={id === "vscode" ? "code" : "star"} {name}>
      <Switch
        isOn={desktop.extras?.includes(id)}
        disabled={isLocked}
        onchange={(isOn) => change({ extras: withExtra(id, isOn) })}
      />
    </Setting>
  {/each}
  <Pane class="dim small effect" position={desktop.keep_apps ? 1 : 0}>
    <div class="facts">
      {#if desktop.keep_apps}
        <span class="row"><Icon name="play" size={14} />Starts faster</span>
      {:else}
        <span class="row"
          ><Icon name="x" size={14} />{isDevbox(desktop) ? "Programs" : "Apps"} close when it stops</span
        >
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
