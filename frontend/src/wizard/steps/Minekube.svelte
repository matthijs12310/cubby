<!-- The name in the Minekube address, and the whitelist: strangers can find a Minekube server. -->
<script>
  import MessageLine from "../../components/MessageLine.svelte";
  import Notice from "../../components/Notice.svelte";
  import Icon from "../../components/Icon.svelte";
  import { MINEKUBE_ENDING } from "../../lib/minecraft.js";
  import { openDown } from "../../lib/motion.svelte.js";
  import Title from "./Title.svelte";

  let { form } = $props();

  function typed(field) {
    if (form.errorAt(field)) form.clearErrors();
    form.save();
  }
</script>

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
    <input
      class={["field", { wrong: form.errorAt("allowed") }]}
      type="text"
      name="allow"
      maxlength="300"
      placeholder="Your Minecraft name"
      aria-label="Players who can join"
      spellcheck="false"
      bind:value={form.allowed}
      oninput={() => typed("allowed")}
      transition:openDown
    />
    <MessageLine message={form.errorAt("allowed")} />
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
  .on-off {
    gap: 12px;
    cursor: pointer;
  }
</style>
