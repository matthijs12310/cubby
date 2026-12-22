<!-- The last step: the name, and all choices. Press one to change it. -->
<script>
  import ExperimentalMark from "../../components/ExperimentalMark.svelte";
  import Icon from "../../components/Icon.svelte";
  import IconButton from "../../components/IconButton.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import { kindOf, SIZES } from "../../lib/minecraft.js";
  import { isExperimental, versionsOf } from "../../lib/versions.svelte.js";
  import { chooseIcon } from "../../server/icon.js";
  import { STARTERS } from "../starters.js";
  import { wizard } from "../wizard.svelte.js";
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

  const rows = $derived([
    { step: "kind", icon: kind.icon, label: "Kind", value: kind.name, experimental: kind.experimental },
    {
      step: "version",
      icon: "clock",
      label: "Version",
      value: isLatest ? "Latest" : form.version,
      note: isLatest ? versionsOf(form.kind)?.latest : "",
      experimental: isExperimental(form.kind, form.version),
    },
    {
      step: "size",
      icon: "users",
      label: "Size",
      value: SIZES.find((size) => size.id === form.size).name,
      note: form.size === "huge" ? `${form.memoryGB} GB, ${form.cpu} CPU` : "",
    },
    { step: "world", icon: "cube", label: "World", value: form.world === "import" ? "Imported" : "New" },
    {
      step: "address",
      icon: "link",
      label: "Friends join at",
      value: form.joinAddress,
      note: addressNote,
      isAddress: true,
    },
    {
      step: "starter",
      icon: "play",
      label: "Friends can start it",
      value: STARTERS.find((starter) => starter.id === form.starter).short,
      note: form.starter === "railway" && !form.isRailwayConnected ? "Not connected yet" : "",
    },
  ]);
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
  .name {
    gap: 14px;
  }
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
