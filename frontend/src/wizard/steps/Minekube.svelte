<!-- The name in the Minekube address, and the whitelist: strangers can find a Minekube server. -->
<script>
  import Avatar from "../../components/Avatar.svelte";
  import List from "../../components/List.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Notice from "../../components/Notice.svelte";
  import Icon from "../../components/Icon.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { Message } from "../../lib/message.svelte.js";
  import { MINEKUBE_ENDING } from "../../lib/minecraft.js";
  import { openDown } from "../../lib/motion.svelte.js";
  import Title from "./Title.svelte";

  let { form } = $props();

  const problem = new Message();

  async function add(_, busy) {
    if (!form.typedPlayer.trim()) return false;
    busy();
    return form.addTypedPlayers();
  }

  function typed(field) {
    if (form.errorAt(field)) form.clearErrors();
    form.save();
  }
</script>

{#snippet player(name)}
  <div class="row player">
    <Avatar {name} server={form} />
    <b class="grow one-line">{name}</b>
    <span class="row can-join"><Icon name="check" size={17} />Can join</span>
    <button
      type="button"
      class="btn square compact"
      title="Remove"
      aria-label="Remove {name}"
      onclick={() => form.removePlayer(name)}><Icon name="x" size={16} /></button
    >
  </div>
{/snippet}

<Title text="Pick your address" />
<label class="row">
  <input
    class={["field grow", { wrong: form.errorAt("minekubeName") }]}
    type="text"
    name="minekube"
    maxlength="16"
    spellcheck="false"
    aria-label="Name in the address"
    bind:value={form.minekubeName}
    oninput={() => typed("minekubeName")}
  />
  <span class="mono dim">{MINEKUBE_ENDING}</span>
</label>
<MessageLine message={form.errorAt("minekubeName")} />

<div class="whitelist column">
  <label class="row on-off">
    <Icon name="lock" size={22} /><b class="grow">Whitelist</b>
    <input
      type="checkbox"
      class="switch"
      name="whitelist"
      bind:checked={form.whitelist}
      onchange={() => form.save()}
    />
  </label>
  <p class="dim">
    Minekube shows servers in a public list, so strangers can find yours. With the whitelist on, only players
    you add can join.
  </p>
  {#if form.whitelist && !form.isForSettings}
    <div class="column" transition:openDown>
      <form class="row" autocomplete="off" onsubmit={(event) => event.preventDefault()}>
        <input
          class={["field grow", { wrong: form.errorAt("allowed") }]}
          type="text"
          name="allow"
          maxlength="300"
          placeholder={form.allowed.length ? "Another player" : "Your Minecraft name"}
          aria-label="Player who can join"
          spellcheck="false"
          bind:value={form.typedPlayer}
          oninput={() => form.errorAt("allowed") && form.clearErrors()}
        />
        <WorkButton type="submit" icon="plus" message={problem} onclick={add}>Add</WorkButton>
      </form>
      <MessageLine message={form.errorAt("allowed") ?? problem.for("")} />
      <List items={form.allowed} keyOf={(name) => name} item={player} />
    </div>
  {/if}
  {#if !form.whitelist}<Notice title="Strangers can join your server" />{/if}
  {#if !form.isForSettings}<p class="dim small row">
      <Icon name="gear" size={15} />Change this later in Settings
    </p>{/if}
</div>

<style>
  .whitelist {
    padding: 12px;
    border: 1px solid var(--line);
    border-radius: 11px;
  }
  .player {
    min-height: 44px;
  }
  .can-join {
    gap: 6px;
    color: var(--accent);
  }
  .on-off {
    gap: 12px;
    cursor: pointer;
  }
</style>
