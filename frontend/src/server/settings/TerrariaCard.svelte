<!-- The rules of a Terraria server. -->
<script>
  import Details from "../../components/Details.svelte";
  import Icon from "../../components/Icon.svelte";
  import Select from "../../components/Select.svelte";
  import Setting from "../../components/Setting.svelte";
  import TextField from "../../components/TextField.svelte";
  import { WORLD_MODES, WORLD_SIZES } from "../../lib/minecraft.js";
  import { changeSettings } from "../../lib/settings.svelte.js";

  let { server } = $props();

  const TEXT = "Message for who joins";
  const choices = (list) => list.map(({ id, name }) => [id, name]);

  const rules = $derived(server.props ?? {});
  const change = (name) => (value) => changeSettings(server, { props: { [name]: value } });
  const type = (name) => (value) => changeSettings(server, { props: { [name]: value } }, { waitMs: 1000 });
</script>

<div class="card column">
  <h2><Icon name="gear" />Game</h2>
  <TextField
    value={rules.motd}
    maxlength="120"
    title={TEXT}
    placeholder={TEXT}
    aria-label={TEXT}
    onchange={type("motd")}
  />
  <Setting icon="lock" name="Password">
    <TextField
      class="short wide"
      maxlength="60"
      placeholder="None"
      autocomplete="off"
      value={rules.password}
      onchange={type("password")}
    />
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
  <Details title="For a new world">
    <Setting icon="cube" name="Size">
      <Select value={rules["world-size"]} options={choices(WORLD_SIZES)} onpick={change("world-size")} />
    </Setting>
    <Setting icon="bolt" name="Difficulty">
      <Select value={rules["world-mode"]} options={choices(WORLD_MODES)} onpick={change("world-mode")} />
    </Setting>
    <Setting icon="star" name="Seed">
      <TextField
        class="short wide"
        maxlength="60"
        value={rules["level-seed"]}
        onchange={type("level-seed")}
      />
    </Setting>
  </Details>
</div>
