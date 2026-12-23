<!-- The plugins that this server has. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import List from "../../components/List.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Row from "../../components/Row.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { ask } from "../../lib/bubble.svelte.js";
  import { data } from "../../lib/data.svelte.js";
  import { hasSteamMods, kindOf, modPage } from "../../lib/minecraft.js";
  import { openDown } from "../../lib/motion.svelte.js";
  import { fileSize } from "../../lib/text.js";
  import { extrasOf } from "./extras.js";
  import {
    adding,
    checkUpdates,
    deleteServerFile,
    deleting,
    updates,
    uploadPlugins,
  } from "./plugins.svelte.js";

  let { server, message, oninstall } = $props();

  const isMods = $derived(kindOf(server).adds === "mods");
  const ending = $derived(hasSteamMods(server) ? ".tmod" : ".jar");
  const files = $derived(data.serverFiles[server.id]?.plugins);
  const rows = $derived.by(() => {
    const installed = (files ?? []).map((file) => ({ ...file, key: file.id || file.name }));
    const isNew = ([key]) => !installed.some((file) => file.key === key);
    const coming = [...adding].filter(isNew).map(([key, { name }]) => ({ key, name, isComing: true }));
    return [...installed, ...coming];
  });
  const extras = $derived(extrasOf(server, data.serverFiles[server.id]));
  const newVersionOf = (file) => updates[server.id]?.[file.name];

  async function upload(event) {
    const input = event.currentTarget;
    const picked = [...input.files];
    input.value = "";
    if (!picked.length) return;
    try {
      await uploadPlugins(server.id, picked);
      if (server.state.status !== "stopped") message.show("Works from the next start");
    } catch (error) {
      message.error(error.message);
    }
  }

  async function lookForUpdates(button, busy) {
    busy();
    const problem = await checkUpdates(server.id);
    if (problem) message.error(problem);
  }

  async function askDelete({ key, name }, button) {
    if (await ask(button, "Delete this file?", name, "Delete"))
      deleteServerFile(server.id, "plugins", name).catch((error) =>
        message.error(error.message, { at: key }),
      );
  }
</script>

{#snippet plugin(file)}
  <Row
    fill={adding.get(file.key) ?? null}
    isDeleting={deleting.has(`${server.id}/plugins/${file.name}`)}
    message={message.for(file.key)}
  >
    <Icon name="plug" />
    <span class="grow">
      {#if file.title}
        <a href={modPage(server, file)} target="_blank" rel="noopener">{file.title}</a>
      {:else}{file.name}{/if}
    </span>
    {#if !file.isComing}
      <span class="dim small">{file.version || (file.size ? fileSize(file.size) : "")}</span>
      {#if newVersionOf(file) && !adding.has(file.key)}
        <button type="button" class="btn compact primary" onclick={() => oninstall(file)}
          >Update to {newVersionOf(file)}</button
        >
      {/if}
      <button
        type="button"
        class="btn compact square danger"
        title="Delete"
        aria-label="Delete plugin"
        onclick={(event) => askDelete(file, event.currentTarget)}><Icon name="x" size={16} /></button
      >
    {/if}
  </Row>
{/snippet}

{#snippet extra({ name, about, link, version })}
  <Row>
    <Icon name="cube" />
    <span class="grow">
      {#if link}<a href={link} target="_blank" rel="noopener">{name}</a>{:else}{name}{/if}
      {#if about}<small>{about}</small>{/if}
    </span>
    <span class="dim small">{version}</span>
  </Row>
{/snippet}

<div class="card column">
  <h2 class="wraps">
    <Icon name="plug" /><span class="grow">Installed</span>
    {#if !hasSteamMods(server)}
      <WorkButton class="compact" {message} onclick={lookForUpdates}>Updates</WorkButton>
    {/if}
    <label class="btn compact" title="Upload your own {ending}">
      <Icon name="folder" size={16} />{ending}<input
        type="file"
        accept={ending}
        multiple
        hidden
        onchange={upload}
      />
    </label>
  </h2>
  <MessageLine message={message.for("")} />
  <List items={rows} keyOf={(file) => file.key} item={plugin} empty={files ? "None yet" : ""} />
  {#if extras.length}
    <div class="extras" transition:openDown>
      <h3>
        Added by Cubby{#if server.state.status === "stopped"}<span class="dim">at the last start</span>{/if}
      </h3>
      <List items={extras} item={extra} />
    </div>
  {/if}
  <p class="dim row small">
    <Icon name="shield" size={16} />
    <span>
      {isMods ? "Mods" : "Plugins"} can change everything on this server. Only add ones you trust.
      {#if hasSteamMods(server)}
        The newest version comes at each start. Friends need tModLoader, and get the mods when they join.
      {:else if isMods}Players may need the same mods.{/if}
    </span>
  </p>
</div>

<style>
  .extras {
    padding-top: 12px;
    border-top: 1px solid var(--line);
  }
  h3 {
    display: flex;
    gap: 8px;
    margin: 0 0 4px;
    font-size: 14px;
    font-weight: 600;
  }
  h3 .dim {
    font-weight: 400;
  }
</style>
