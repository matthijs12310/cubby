<!-- A folder with its files. It is on the Files page, and in the Files tab of a server. -->
<script>
  import { untrack } from "svelte";
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import { Message } from "../lib/message.svelte.js";
  import { fadeIn, riseIn, slideInFolder, slideOutFolder, smoothSize } from "../lib/motion.svelte.js";
  import { open } from "../lib/page.svelte.js";
  import FolderPath from "./FolderPath.svelte";
  import FileList from "./FileList.svelte";
  import { folders, loadFolder, uploadFiles } from "./files.svelte.js";

  let {
    /** The folder to show, like "servers/my-server/world". "" is the first one. */
    folder,
    /** You can not go higher than this one. */
    root = "",
    /** Gives the address of a folder. */
    linkTo,
    hasHelp = false,
  } = $props();

  const message = new Message();

  /** The folder that is on the screen. The old one stays until the new one is loaded. */
  let shown = $state(null);
  let previous = null;
  let isMounted = false;
  /** Loading takes a moment. */
  let isSlow = $state(false);
  let box = $state();
  /** The card opens when the first folder is there. After that, folders slide. */
  let inside = $state();
  smoothSize(
    () => inside,
    "height",
    () => shown === null,
  );
  /** Folder -> how far it was scrolled. */
  const scrolled = {};
  /** For the movement: 1 is deeper, -1 is back. */
  let direction = $state(0);
  /** The first folder came a moment after the page. */
  let isLate = false;
  const comeIn = (node) => (direction || !isLate ? slideInFolder(node, direction) : riseIn(node));

  $effect(() => {
    const wanted = folder;
    return untrack(() => openFolder(wanted)); // only another folder opens a folder
  });

  /** Gives a function that stops it. */
  function openFolder(wanted) {
    if (folders[wanted]) show(wanted);
    isMounted = true;
    const timer = setTimeout(() => (isSlow = wanted !== shown), 120);
    load(wanted).finally(() => clearTimeout(timer));
    return () => clearTimeout(timer);
  }

  async function load(wanted) {
    const wasKnown = !!folders[wanted];
    try {
      await loadFolder(wanted);
    } catch (error) {
      if (wanted !== folder) return;
      if (wanted === root)
        folders[wanted] ??= []; // a server that never started has no files yet
      else if (!wasKnown) return open(linkTo(root), { replace: true });
      else message.error(error.message);
    }
    if (wanted === folder) show(wanted);
  }

  function show(next) {
    isSlow = false;
    if (next === shown) return;
    if (shown !== null && box) scrolled[shown] = box.scrollTop;
    previous = shown;
    isLate = shown === null && isMounted;
    direction = shown === null ? 0 : next.length > shown.length ? 1 : -1;
    shown = next;
  }

  /** The place in the new folder: at the top, or where you were. */
  $effect(() => {
    if (box && shown !== null) box.scrollTop = direction > 0 ? 0 : (scrolled[shown] ?? 0);
  });

  const upload = (files) => uploadFiles(files, shown ?? folder, (text) => message.error(text));

  // ---- drag files into the page

  let dragDepth = $state(0);
  const hasFiles = (event) => event.dataTransfer?.types.includes("Files");

  function dropped(event) {
    if (!hasFiles(event)) return;
    event.preventDefault();
    dragDepth = 0;
    const files = [...event.dataTransfer.items]
      .filter((item) => !item.webkitGetAsEntry?.()?.isDirectory) // a folder can't be sent as one file
      .map((item) => item.getAsFile())
      .filter(Boolean);
    if (files.length) upload(files);
    else message.error("Pick files, not a folder. Or zip it first");
  }
</script>

<div class="whole-page" data-tab-body>
  <header class="head">
    <FolderPath folder={shown ?? folder} {root} {linkTo} />
    <label class="btn primary upload">
      <Icon name="plus" size={16} />Upload<input
        type="file"
        multiple
        hidden
        onchange={(event) => {
          upload(event.currentTarget.files);
          event.currentTarget.value = "";
        }}
      />
    </label>
    {#if hasHelp}<HelpButton />{/if}
  </header>
  <MessageLine message={message.for("")} />

  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    class={["card files", { drop: dragDepth > 0 }]}
    bind:this={box}
    ondragenter={(event) => hasFiles(event) && (dragDepth += 1)}
    ondragleave={(event) => hasFiles(event) && (dragDepth -= 1)}
    ondragover={(event) => hasFiles(event) && event.preventDefault()}
    ondrop={dropped}
  >
    <div class="inside" bind:this={inside}>
      {#if shown === null}
        {#if isSlow}<div class="nothing" in:fadeIn><cube-load size="40"></cube-load></div>{/if}
      {:else}
        {#key shown}
          <div in:comeIn|global out:slideOutFolder={() => ({ direction, scrolled: scrolled[previous] ?? 0 })}>
            <FileList folder={shown} {linkTo} {message} loadingPath={isSlow ? folder : null} />
          </div>
        {/key}
      {/if}
    </div>
  </div>
</div>

<style>
  .files {
    position: relative;
    flex: 1;
    min-height: 0;
    overflow: hidden auto;
    transition:
      border-color 0.2s,
      background-color 0.2s;
  }
  .drop {
    background: var(--soft);
    border-color: var(--accent);
  }
  .nothing {
    display: grid;
    place-items: center;
    padding: 70px 20px;
    color: var(--dim);
  }
  @media (max-width: 760px) {
    .upload {
      flex: none;
      justify-content: center;
      gap: 0;
      width: 44px;
      padding: 0;
      font-size: 0;
    }
  }
</style>
