<!-- Icon, name, kind, version, and when it stops by itself. -->
<script>
  import Group from "./Group.svelte";
  import { onMount } from "svelte";
  import ExperimentalMark from "../../components/ExperimentalMark.svelte";
  import Icon from "../../components/Icon.svelte";
  import IconButton from "../../components/IconButton.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Select from "../../components/Select.svelte";
  import Setting from "../../components/Setting.svelte";
  import Switch from "../../components/Switch.svelte";
  import TextField from "../../components/TextField.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { isBedrock, isTerraria, KINDS, kindOf } from "../../lib/minecraft.js";
  import { canLetOthersIn } from "../../lib/other-versions.js";
  import { changeSettings } from "../../lib/settings.svelte.js";
  import { isExperimental, loadVersions, versionsOf } from "../../lib/versions.svelte.js";
  import { pickIcon } from "../icon.js";
  import { changeKind } from "./change-kind.js";
  import OtherVersions from "./OtherVersions.svelte";

  let { server } = $props();

  const IDLE = [
    [5, "5 min"],
    [10, "10 min"],
    [20, "20 min"],
    [30, "30 min"],
    [60, "1 hour"],
    [0, "Never"],
  ];
  const LONGEST = [2, 4, 8, 12, 23].map((hours) => [hours, `${hours} h`]);

  const kind = $derived(kindOf(server));
  const kinds = $derived(kind.isAlone ? [kind] : KINDS.filter((other) => !other.isAlone));
  const versions = $derived.by(() => {
    const newest = data.latest[kind.id];
    const known = versionsOf(kind.id);
    const all = known?.versions ?? [];
    const experimental = known?.experimental ?? [];
    const isKnown = server.version === "latest" || all.includes(server.version);
    return [
      ["latest", newest ? `Latest (${newest})` : "Latest"],
      ...all.map((version) => [
        version,
        experimental.includes(version) ? `${version} (experimental)` : version,
      ]),
      ...(isKnown ? [] : [[server.version, server.version]]),
    ];
  });
  const askVersions = () => loadVersions(kind.id).catch(() => {}); // then there is only "Latest"
  onMount(askVersions);

  const nameMessage = new Message();
  const kindMessage = new Message();
  let isChangingKind = $state(false);

  function rename(name) {
    if (!name.trim()) return nameMessage.error("Give the server a name", { stays: true });
    nameMessage.clear();
    changeSettings(server, { name: name.trim() }, { waitMs: 1000 });
  }

  async function pickKind(id, list) {
    isChangingKind = true;
    try {
      await changeKind(
        server,
        KINDS.find((other) => other.id === id),
        list,
      );
      askVersions();
    } catch (error) {
      kindMessage.error(error.message);
    }
    isChangingKind = false;
    list.value = kind.id; // the old one, if you did not want it after all
  }
</script>

{#snippet kindMark()}{#if kind.experimental}<ExperimentalMark text={kind.experimental} />{/if}{/snippet}
{#snippet versionMark()}{#if isExperimental(kind.id, server.version)}<ExperimentalMark />{/if}{/snippet}

<Group icon="cube" title="General">
  <div class="row">
    <IconButton {server} onclick={(event) => pickIcon(server, event.currentTarget, nameMessage)} />
    <TextField
      class={["field grow", { wrong: nameMessage.current?.isError }]}
      value={server.name}
      maxlength="40"
      aria-label="Name"
      onchange={rename}
    />
  </div>
  <MessageLine message={nameMessage.current} />
  <Setting icon="cube" name="Kind" mark={kindMark}>
    <Select
      value={kind.id}
      options={kinds.map(({ id, name }) => [id, name])}
      disabled={isChangingKind}
      onpick={pickKind}
    />
  </Setting>
  <MessageLine message={kindMessage.current} />
  {#if !isTerraria(server) && !isBedrock(server)}
    <Setting icon="tag" name="Version" mark={versionMark}>
      <Select
        value={server.version}
        options={versions}
        onfocus={askVersions}
        onpick={(version) => changeSettings(server, { version })}
      />
    </Setting>
    {#if canLetOthersIn(server)}<OtherVersions {server} />{/if}
  {/if}
  <Setting icon="moon" name="Stop when empty">
    <Select
      value={server.idle_min}
      options={IDLE}
      onpick={(minutes) => changeSettings(server, { idle_min: Number(minutes) })}
    />
  </Setting>
  <Setting icon="clock" name="Longest run">
    <Select
      value={server.max_hours}
      options={LONGEST}
      onpick={(hours) => changeSettings(server, { max_hours: Number(hours) })}
    />
  </Setting>
  <Setting icon="restart" name="Then restart">
    <Switch
      isOn={server.restart_at_end}
      label="Restart after the longest run when somebody plays"
      onchange={(isOn) => changeSettings(server, { restart_at_end: isOn })}
    />
  </Setting>
</Group>
