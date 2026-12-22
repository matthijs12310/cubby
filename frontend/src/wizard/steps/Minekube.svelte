<!-- The name in the Minekube address, and the whitelist: strangers can find a Minekube server. -->
<script>
  import MessageLine from "../../components/MessageLine.svelte";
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
<label class="f">
  <input
    class={["in g", { badf: form.errorAt("minekubeName") }]}
    type="text"
    name="minekube"
    maxlength="16"
    spellcheck="false"
    aria-label="Name in the address"
    bind:value={form.minekubeName}
    oninput={() => typed("minekubeName")}
  />
  <span class="m dim">{MINEKUBE_ENDING}</span>
</label>
<MessageLine message={form.errorAt("minekubeName")} />

<div class="box col">
  <label class="f switch">
    <Icon name="lock" size={22} /><b class="g">Whitelist</b>
    <input
      type="checkbox"
      class="sw"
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
      class={["in", { badf: form.errorAt("allowed") }]}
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
  {#if !form.whitelist}<p class="warn" transition:openDown>Strangers can join your server</p>{/if}
  {#if !form.isForSettings}<p class="dim small f">
      <Icon name="gear" size={15} />Change this later in Settings
    </p>{/if}
</div>

<style>
  .box {
    padding: 12px;
    border: 1px solid var(--line);
    border-radius: 11px;
  }
  .switch {
    gap: 12px;
    cursor: pointer;
  }
</style>
