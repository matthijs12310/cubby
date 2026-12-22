<!-- The files and folders in one folder. -->
<script>
  import Icon from "../components/Icon.svelte";
  import List from "../components/List.svelte";
  import Row from "../components/Row.svelte";
  import ServerIcon from "../components/ServerIcon.svelte";
  import Spinner from "../components/Spinner.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { findServer } from "../lib/data.svelte.js";
  import { dateAndTime, fileSize } from "../lib/text.js";
  import { deleteFile, deleting, downloadUrl, folders, inFolder, uploads } from "./files.svelte.js";

  let {
    folder,
    linkTo,
    /** A Message, for errors under a row. */
    message,
    /** This folder is being opened. */
    loadingPath,
  } = $props();

  const files = $derived.by(() => {
    const here = folders[folder] ?? [];
    const coming = uploads.filter((upload) => upload.folder === folder);
    const isNew = ({ name }) => !here.some((file) => file.name === name);
    return [...here, ...coming.filter(isNew)].map((file) => {
      const path = inFolder(folder, file.name);
      const [, serverId] = path.match(/^servers\/([^/]+)$/) ?? [];
      return {
        ...file,
        path,
        /** The folder of a server has its name and icon. */
        server: findServer(serverId),
        upload: coming.find((upload) => upload.path === path),
      };
    });
  });

  /** A server is deleted in its settings. */
  const canDelete = (file) => !file.upload && !file.server && file.path !== "servers";

  async function askDelete(file, button) {
    const isSure = await ask(
      button,
      file.dir ? "Delete this folder?" : "Delete this file?",
      file.dir ? `${file.name} and everything in it is gone for good.` : file.name,
      "Delete",
    );
    if (isSure)
      deleteFile(folder, file.name).catch((error) => message.error(error.message, { at: file.path }));
  }
</script>

{#snippet row(file)}
  <Row fill={file.upload} isDeleting={deleting.has(file.path)} message={message.for(file.path)}>
    {#if file.dir}
      <a class="open" href={linkTo(file.path)}>
        {#if file.path === loadingPath}<Spinner />
        {:else if file.server}<ServerIcon server={file.server} size={20} />
        {:else}<Icon name="folder" size={20} />{/if}
        <span class="one-line">{file.server?.name ?? file.name}</span>
      </a>
    {:else}
      <span class="open"
        ><Icon name="file" size={20} /><span class="one-line" title={file.name}>{file.name}</span></span
      >
      <span class="dim small">{file.size == null ? "" : fileSize(file.size)}</span>
    {/if}
    {#if file.mtime}<span class="dim small when">{dateAndTime(file.mtime)}</span>{/if}
    {#if !file.dir && !file.upload}
      <a
        class="btn compact square"
        href={downloadUrl(file.path)}
        download
        title="Download"
        aria-label="Download {file.name}"><Icon name="save" size={16} /></a
      >
    {/if}
    {#if canDelete(file)}
      <button
        type="button"
        class="btn compact square danger"
        title="Delete"
        aria-label="Delete {file.name}"
        onclick={(event) => askDelete(file, event.currentTarget)}><Icon name="x" size={16} /></button
      >
    {/if}
  </Row>
{/snippet}

{#if files.length}
  <div class="rows"><List items={files} keyOf={(file) => file.name} item={row} /></div>
{:else}
  <div class="nothing"><Icon name="folder" size={40} /><span>Empty</span></div>
{/if}

<style>
  .rows :global(.list-row) {
    margin: 0 -8px;
    padding: 0 8px;
    border-radius: 10px;
  }
  .rows :global(.list-row:hover) {
    background: var(--field);
  }
  .open {
    flex: 1;
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
    min-height: 46px;
  }
  .open > :global(.icon) {
    color: var(--accent);
  }
  .open > :global(.spin) {
    margin: 0 1px;
  }
  .nothing {
    display: grid;
    place-items: center;
    gap: 12px;
    padding: 70px 20px;
    color: var(--dim);
  }
  @media (max-width: 760px) {
    .when {
      display: none;
    }
  }
</style>
