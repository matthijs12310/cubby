<!-- Where you are: Files > servers > Survival. Press a name to go back there. -->
<script>
  import { findServer } from "../lib/data.svelte.js";
  import { fadeAtPlace, fadeFromLeft, smoothSize } from "../lib/motion.svelte.js";

  let { folder, root, linkTo } = $props();

  const steps = $derived.by(() => {
    const names = folder ? folder.split("/") : [];
    const all = names.map((name, index) => {
      const path = names.slice(0, index + 1).join("/");
      return { path, name: serverName(path) ?? name };
    });
    const below = all.filter(({ path }) => path.length > root.length);
    return [{ path: root, name: "Files" }, ...below];
  });

  /** The folder of a server has its name. */
  const serverName = (path) => {
    const [, id] = path.match(/^servers\/([^/]+)$/) ?? [];
    return findServer(id)?.name;
  };

  let list = $state();
  // A long path takes two lines on a phone.
  smoothSize(
    () => list,
    "height",
    () => steps.length,
  );
  $effect(() => {
    steps;
    list.lastElementChild.scrollIntoView({ block: "nearest", inline: "end" });
  });
</script>

<nav class={["crumbs grow", { "in-server": root }]} aria-label="Folder" bind:this={list}>
  {#each steps as { path, name }, index (path)}
    <span class="step" in:fadeFromLeft out:fadeAtPlace>
      {#if index}<i class="arrow"></i>{/if}
      <a class="one-line" href={linkTo(path)} aria-current={path === folder ? "page" : undefined}>{name}</a>
    </span>
  {/each}
</nav>

<style>
  .crumbs {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 2px;
    min-width: 0;
    min-height: 42px;
    font-size: 17px;
  }
  .step {
    display: flex;
    align-items: center;
    gap: 2px;
  }
  a {
    max-width: 260px;
    padding: 6px 9px;
    color: var(--dim);
    border-radius: 9px;
    transition:
      background-color 0.15s,
      color 0.15s;
  }
  .in-server .step:first-child a {
    padding-left: 0;
  }
  a:hover {
    color: var(--ink);
    background: var(--card);
  }
  a[aria-current] {
    color: var(--ink);
    font-weight: 650;
  }
  @media (max-width: 760px) {
    .crumbs {
      font-size: 16px;
    }
    a {
      max-width: 44vw;
      padding: 6px 7px;
    }
  }
</style>
