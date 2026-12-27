<!-- The backups of this server, and import a world. -->
<script>
  import { onMount } from "svelte";
  import Icon from "../../components/Icon.svelte";
  import List from "../../components/List.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Row from "../../components/Row.svelte";
  import Select from "../../components/Select.svelte";
  import Setting from "../../components/Setting.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { api } from "../../lib/api.js";
  import { ask } from "../../lib/bubble.svelte.js";
  import { kindOf } from "../../lib/minecraft.js";
  import { data } from "../../lib/data.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { openDown, smoothSize } from "../../lib/motion.svelte.js";
  import { changeSettings } from "../../lib/settings.svelte.js";
  import { fileSize, shortDate } from "../../lib/text.js";
  import { zipProblem } from "../../lib/upload-world.js";
  import { deleteServerFile, deleting, loadServerFiles } from "../plugins/plugins.svelte.js";
  import {
    backupProgress,
    followBackup,
    importing,
    importText,
    importWorld,
    makeBackup,
  } from "./backups.svelte.js";

  let { server } = $props();

  const EVERY = [
    [1, "Every hour"],
    [3, "Every 3 hours"],
    [6, "Every 6 hours"],
    [12, "Every 12 hours"],
    [24, "Every day"],
    [168, "Every week"],
    [0, "Off"],
  ];

  const url = $derived(`/api/mc/servers/${server.id}/backups`);
  const backups = $derived(data.serverFiles[server.id]?.backups);
  const progress = $derived(backupProgress[server.id]);
  const isMaking = $derived(typeof progress === "number");
  const isStopped = $derived(server.state.status === "stopped");
  const isImporting = $derived(importing.id === server.id);

  const message = new Message();
  let button = $state();
  smoothSize(
    () => button,
    "width",
    () => String(progress).length,
  );
  const importMessage = new Message();
  const showError = (error) => message.error(error.message);

  onMount(() => {
    loadServerFiles(server.id).catch(showError);
    followBackup(server.id).catch(showError);
  });

  async function restore(name, button, busy) {
    if (!isStopped) throw new Error("Stop the server first, then restore");
    if (!(await ask(button, "Restore this backup?", "It replaces the current world.", "Restore", "Cancel")))
      return false;
    busy();
    await api("POST", `${url}/${encodeURIComponent(name)}/restore`);
  }

  /** The end of the file name tells why it was made (servers/mc_supervisor.py). */
  function reasonOf(name) {
    if (/_import\.zip$/.test(name)) return "Imported";
    if (/_auto\.zip$/.test(name)) return "Automatic";
    const [, kind] = name.match(/_before-(\w+)\.zip$/) ?? [];
    return kind ? `Before the change to ${kindOf({ kind }).name}` : "";
  }

  async function askDelete({ name, mtime }, button) {
    if (await ask(button, "Delete this backup?", shortDate(mtime), "Delete"))
      deleteServerFile(server.id, "backups", name).catch((error) =>
        message.error(error.message, { at: name }),
      );
  }

  function pickWorld(event) {
    const [file] = event.currentTarget.files;
    event.currentTarget.value = "";
    if (!file) return;
    const problem = zipProblem(file);
    if (problem) importMessage.error(problem);
    else importWorld(server.id, file).catch(showError);
  }
</script>

{#snippet backup({ name, size, mtime })}
  <Row isDeleting={deleting.has(`${server.id}/backups/${name}`)} message={message.for(name)}>
    <Icon name="clock" />
    <span class="grow" title={name}>
      {shortDate(mtime)}
      {#if reasonOf(name)}<small>{reasonOf(name)}</small>{/if}
      <small class="on-phone">{fileSize(size)}</small>
    </span>
    <span class="dim small beside">{fileSize(size)}</span>
    <WorkButton
      class="compact square"
      icon="undo"
      {message}
      at={name}
      title="Restore"
      aria-label="Restore"
      onclick={(button, busy) => restore(name, button, busy)}
    />
    <a
      class="btn compact square"
      href="{url}/{encodeURIComponent(name)}"
      download
      title="Download"
      aria-label="Download"
    >
      <Icon name="save" size={16} />
    </a>
    <button
      type="button"
      class="btn compact square danger"
      title="Delete"
      aria-label="Delete backup"
      onclick={(event) => askDelete({ name, mtime }, event.currentTarget)}><Icon name="x" size={16} /></button
    >
  </Row>
{/snippet}

<div class="two-columns wide-first" data-tab-body>
  <div class="card column">
    <h2>
      <Icon name="archive" /><span class="grow">Backups</span>
      <button
        type="button"
        class="btn compact"
        bind:this={button}
        disabled={isMaking}
        onclick={() => makeBackup(server.id).catch(showError)}
      >
        {#if isMaking}<Spinner />{progress}%
        {:else if progress === "done"}<span class="tick"><Icon name="check" size={16} /></span>Done
        {:else}<Icon name="plus" size={16} />Back up now{/if}
      </button>
    </h2>
    <Setting icon="restart" name="Automatic" title="Only when somebody played">
      <Select
        value={server.backup_hours}
        options={EVERY}
        onpick={(hours) => changeSettings(server, { backup_hours: Number(hours) })}
      />
    </Setting>
    <MessageLine message={message.for("")} />
    {#if isMaking}
      <div class="bar" transition:openDown><i style:transform="scaleX({progress / 100})"></i></div>
    {/if}
    <List items={backups ?? []} keyOf={({ name }) => name} item={backup} empty={backups ? "None yet" : ""} />
  </div>

  {#if !kindOf(server).isAlone}
    <div class="card column">
      <h2><Icon name="folder" />Import a world</h2>
      <label class={["btn", { working: isImporting }]}>
        {#if isImporting}<Spinner />{:else}<Icon name="folder" size={16} />{/if}Choose .zip<input
          type="file"
          accept=".zip,application/zip"
          hidden
          onchange={pickWorld}
        />
      </label>
      <MessageLine message={importMessage.current} />
      <p class="dim small" role="status">
        {importText[server.id] ?? "A Java world. It appears in the backups, then press Restore."}
      </p>
    </div>
  {/if}
</div>

<style>
  .two-columns.wide-first {
    grid-template-columns: 2fr minmax(300px, 1fr);
  }

  .on-phone {
    display: none !important;
  }

  @media (max-width: 1010px) {
    .two-columns.wide-first {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  @media (max-width: 760px) {
    .on-phone {
      display: block !important;
    }
    .beside {
      display: none;
    }
  }
</style>
