<!-- Under "Version": can players with a newer or older Minecraft join? -->
<script>
  import RiskyVersions from "../../components/RiskyVersions.svelte";
  import Select from "../../components/Select.svelte";
  import Setting from "../../components/Setting.svelte";
  import Switch from "../../components/Switch.svelte";
  import { openDown } from "../../lib/motion.svelte.js";
  import { OLDEST, olderVersions, riskyVersions } from "../../lib/other-versions.js";
  import { changeSettings } from "../../lib/settings.svelte.js";

  let { server } = $props();

  const joins = $derived(server.joins ?? { newer: false, older: "", risky: false });
  const versions = $derived.by(() => {
    const all = olderVersions(server);
    return all.includes(joins.older) ? all : [joins.older, ...all]; // the server went back to an older version
  });
  const risky = $derived(riskyVersions(server, joins));
  const change = (part) => changeSettings(server, { joins: { ...joins, ...part } });
</script>

<Setting icon="users" name="Newer Minecraft can join">
  <Switch isOn={joins.newer} onchange={(newer) => change({ newer })} />
</Setting>
<Setting icon="clock" name="Older Minecraft can join">
  <Switch isOn={!!joins.older} onchange={(isOn) => change({ older: isOn ? OLDEST : "" })} />
</Setting>
{#if joins.older}
  <label class="setting back-to" transition:openDown>
    <span class="dim">Back to</span>
    <Select
      value={joins.older}
      options={versions.map((version) => [version, version])}
      onpick={(older) => change({ older })}
    />
  </label>
{/if}
{#if risky}
  <RiskyVersions versions={risky} isAllowed={joins.risky} onchange={(isOn) => change({ risky: isOn })} />
{/if}

<style>
  .back-to {
    padding-left: 28px;
  }
</style>
