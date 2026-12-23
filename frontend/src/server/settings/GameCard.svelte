<!-- The rules of the game, from server.properties of Minecraft. -->
<script>
  import Group from "./Group.svelte";
  import Details from "../../components/Details.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Select from "../../components/Select.svelte";
  import Setting from "../../components/Setting.svelte";
  import Switch from "../../components/Switch.svelte";
  import TextField from "../../components/TextField.svelte";
  import { isBedrock } from "../../lib/minecraft.js";
  import { Message } from "../../lib/message.svelte.js";
  import { setWhitelist } from "../../lib/players.svelte.js";
  import { isRunning } from "../../lib/servers.svelte.js";
  import { changeSettings } from "../../lib/settings.svelte.js";

  let { server } = $props();

  const TEXT = "Message in the server list";
  const named = (names) => names.map((name) => [name.toLowerCase(), name]);
  const DIFFICULTIES = named(["Peaceful", "Easy", "Normal", "Hard"]);
  const MODES = named(["Survival", "Creative", "Adventure", "Spectator"]);

  const isJava = $derived(!isBedrock(server));
  const modes = $derived(isJava ? MODES : MODES.filter(([id]) => id !== "spectator"));
  const rules = $derived(server.props ?? {});
  const message = new Message();

  const change = (name) => (value) => changeSettings(server, { props: { [name]: value } });
  const type = (name) => (value) => changeSettings(server, { props: { [name]: value } }, { waitMs: 1000 });

  function switchWhitelist(isOn) {
    change("white-list")(isOn);
    if (isRunning(server)) setWhitelist(server.id, isOn).catch((error) => message.error(error.message)); // works at once
  }
</script>

{#snippet onOff(name)}<Switch isOn={!!rules[name]} onchange={change(name)} />{/snippet}

<Group icon="pad" title="Game" note={DIFFICULTIES.find(([id]) => id === rules.difficulty)?.[1]}>
  <TextField
    value={rules.motd}
    maxlength="120"
    title={TEXT}
    placeholder={TEXT}
    aria-label={TEXT}
    onchange={type("motd")}
  />
  <Setting icon="skull" name="Difficulty">
    <Select value={rules.difficulty} options={DIFFICULTIES} onpick={change("difficulty")} />
  </Setting>
  <Setting icon="pencil" name="Game mode">
    <Select value={rules.gamemode} options={modes} onpick={change("gamemode")} />
  </Setting>
  <Setting icon="users" name="Max players">
    <TextField
      class="short"
      type="number"
      min="1"
      max="200"
      value={rules["max-players"]}
      onchange={type("max-players")}
    />
  </Setting>
  {#if isJava}<Setting icon="swords" name="PvP">{@render onOff("pvp")}</Setting>{/if}
  <Setting icon="lock" name="Whitelist"
    ><Switch isOn={!!rules["white-list"]} onchange={switchWhitelist} /></Setting
  >
  <MessageLine message={message.current} />
  <Details title="More">
    <Setting icon="eye" name="View distance">
      <TextField
        class="short"
        type="number"
        min="3"
        max="32"
        value={rules["view-distance"]}
        onchange={type("view-distance")}
      />
    </Setting>
    <Setting icon="sprout" name="Seed" title="Only for a new world">
      <TextField
        class="short wide"
        maxlength="60"
        value={rules["level-seed"]}
        onchange={type("level-seed")}
      />
    </Setting>
    {#if isJava}
      <Setting icon="shield" name="Mojang login check" title="Off lets players in without a bought game">
        {@render onOff("online-mode")}
      </Setting>
      <Setting icon="heart" name="Hardcore">{@render onOff("hardcore")}</Setting>
      <Setting icon="send" name="Allow flight">{@render onOff("allow-flight")}</Setting>
    {/if}
  </Details>
</Group>
