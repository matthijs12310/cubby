<!-- The last step: the name, and all choices. -->
<script>
  import IconButton from "../../components/IconButton.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import { ADDRESSES, kindOf, sizesOf, WORLD_MODES, WORLD_SIZES } from "../../lib/minecraft.js";
  import { canLetOthersIn } from "../../lib/other-versions.js";
  import { isExperimental, versionsOf } from "../../lib/versions.svelte.js";
  import { chooseIcon } from "../../server/icon.js";
  import { JOINS } from "../joins.js";
  import { STARTERS } from "../starters.js";
  import Choices from "./Choices.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const kind = $derived(kindOf(form));
  const isLatest = $derived(form.version === "latest");
  const addressNote = $derived.by(() => {
    if (!form.address || form.address === "modal") return "New address each start";
    return form.address === "playit" && !form.isPlayitConnected ? "Not connected yet" : "";
  });

  async function pickIcon(button) {
    try {
      const choice = await chooseIcon(button, form.picture ? "own:" : form.icon);
      if (!choice) return;
      form.picture = choice.image ? choice : null;
      if (!choice.image) form.icon = choice.icon;
      form.save();
    } catch (error) {
      form.showError("icon", error.message);
    }
  }

  const nameIn = (list, picked) => list.find(({ id }) => id === picked).name;
  const worldRows = $derived(
    form.isTerraria
      ? [
          { step: "worldSize", icon: "globe", label: "World", value: nameIn(WORLD_SIZES, form.worldSize) },
          {
            step: "worldMode",
            icon: "skull",
            label: "Difficulty",
            value: nameIn(WORLD_MODES, form.worldMode),
          },
        ]
      : [
          {
            step: "world",
            icon: "globe",
            label: "World",
            value: form.world === "import" ? "Imported" : "New",
          },
        ],
  );

  function whitelistText({ whitelist, allowed }) {
    if (!whitelist) return "Off";
    return allowed.length > 2 ? `${allowed.length} players` : allowed.join(", ") || "Nobody yet";
  }

  const rows = $derived(
    [
      { step: "kind", icon: kind.icon, label: "Kind", value: kind.name, experimental: kind.experimental },
      !form.isTerraria &&
        !form.isBedrock && {
          step: "version",
          icon: "tag",
          label: "Version",
          value: isLatest ? "Latest" : form.version,
          note: isLatest ? versionsOf(form.kind)?.latest : "",
          experimental: isExperimental(form.kind, form.version),
        },
      canLetOthersIn(form) && {
        step: "joins",
        icon: "users",
        label: "Can join",
        value: JOINS.find(({ id }) => id === form.joins).name,
      },
      {
        step: "size",
        icon: "users",
        label: "Size",
        value: sizesOf(form).find((size) => size.id === form.size).name,
        note: form.size === "huge" ? `${form.memoryGB} GB, ${form.cpu} CPU` : "",
      },
      ...(form.isBedrock ? [] : worldRows),
      {
        step: form.isBedrock ? "playit" : "address",
        icon: "link",
        label: form.joinAddress ? "Friends join at" : "Join address",
        value: form.joinAddress || ADDRESSES.find(({ id }) => id === (form.address || "modal")).name,
        note: addressNote,
        isAddress: !!form.joinAddress,
      },
      form.address === "minekube" && {
        step: "minekube",
        icon: "lock",
        label: "Whitelist",
        value: whitelistText(form),
      },
      {
        step: "starter",
        icon: "play",
        label: "Friends can start it",
        value: STARTERS.find((starter) => starter.id === form.starter).short,
        note: form.starter === "railway" && !form.isRailwayConnected ? "Not connected yet" : "",
      },
    ].filter(Boolean),
  );
</script>

<Title text="Give it a name" />
<div class="row name">
  <IconButton
    server={{ id: form.draft?.id, icon: form.icon }}
    picture={form.picture?.image}
    onclick={(event) => pickIcon(event.currentTarget)}
  />
  <input
    class="field"
    type="text"
    name="name"
    maxlength="40"
    placeholder={form.automaticName}
    aria-label="Name"
    bind:value={form.name}
    oninput={() => form.save()}
  />
</div>
<MessageLine message={form.errorAt("icon")} />
<Choices {rows} />

<style>
  .name {
    gap: 14px;
  }
</style>
