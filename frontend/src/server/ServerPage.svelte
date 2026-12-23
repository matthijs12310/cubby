<!-- The page of one Minecraft server. For another server it is made again. -->
<script>
  import { untrack } from "svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import FileBrowser from "../files/FileBrowser.svelte";
  import { data } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { fadeIn, openDown, openOneByOne } from "../lib/motion.svelte.js";
  import { linkTo, page } from "../lib/page.svelte.js";
  import { followPlayers } from "../lib/players.svelte.js";
  import { screen } from "../lib/screen.svelte.js";
  import { isRunning, restartServer } from "../lib/servers.svelte.js";
  import { serverMessage } from "../lib/settings.svelte.js";
  import { askRestart } from "./ask-restart.js";
  import Backups from "./backups/Backups.svelte";
  import Console from "./console/Console.svelte";
  import Logs from "./logs/Logs.svelte";
  import { flyOnChange } from "./fly.svelte.js";
  import { noticeOf } from "./notice.js";
  import Players from "./players/Players.svelte";
  import Plugins from "./plugins/Plugins.svelte";
  import ServerHeader from "./ServerHeader.svelte";
  import Settings from "./settings/Settings.svelte";
  import Tabs from "./Tabs.svelte";
  import { currentTab } from "./tabs.js";

  let { server } = $props();

  const id = $derived(server.id);
  const tab = $derived(currentTab(server, page.tab));
  const notice = $derived(noticeOf(server));
  const message = new Message();

  /** Some settings only work after a restart. */
  const needsRestart = $derived(tab === "settings" && isRunning(server) && !!server.state.stale);

  async function restart(button) {
    if (!(await askRestart(server, button))) return false;
    restartServer(id).catch((error) => message.error(error.message));
    return false; // the button is gone now
  }

  // Who plays. The lists in Players are also there when the server is off.
  let playersProblem = $state("");
  const isFollowingPlayers = $derived(screen.isVisible && (isRunning(server) || tab === "players"));
  $effect(() => {
    if (isFollowingPlayers) return followPlayers(id, (problem) => (playersProblem = problem));
  });

  /** A server that is off: its name and Start are in the middle, where the log is when it is on. */
  const isAsleep = $derived(tab === "console" && server.state.status === "stopped");
  let body = $state();
  flyOnChange(
    () => body,
    () => isAsleep,
  );

  // Another tab opens.
  let openedTab = untrack(() => tab);
  $effect(() => {
    if (tab === openedTab) return;
    openedTab = tab;
    openOneByOne(body.querySelector("[data-tab-body]"));
  });
</script>

<div class={["whole-page", { asleep: isAsleep }]} bind:this={body}>
  {#if isAsleep}<div class="glow" out:fadeIn></div>{/if}
  <ServerHeader {server} {message} {isAsleep} />
  <MessageLine message={message.current} />
  <MessageLine message={serverMessage.current} />
  {#if notice}
    <Notice kind={notice.kind} title={notice.title} text={notice.text} data-part="notice">
      {#if notice.link && notice.link.href !== linkTo.server(id, tab)}
        <a class="btn compact" href={notice.link.href}>{notice.link.name}</a>
      {/if}
    </Notice>
  {/if}
  <Tabs {server} {tab} />

  <div class="body" inert={!data.areServersReal}>
    {#if isAsleep}<!-- nothing: the name is here -->
    {:else if tab === "console"}<Console {server} />
    {:else if tab === "players"}<Players {server} problem={playersProblem} />
    {:else if tab === "plugins"}<Plugins {server} />
    {:else if tab === "backups"}<Backups {server} />
    {:else if tab === "logs"}<Logs {server} />
    {:else if tab === "files"}
      <FileBrowser folder={page.folder} root="servers/{id}" linkTo={linkTo.serverFiles} />
    {:else if tab === "settings"}<Settings {server} />{/if}
  </div>

  {#if needsRestart}
    <div class="stale" role="status" transition:openDown>
      <Icon name="undo" /><span class="grow">New settings need a restart</span>
      <WorkButton class="primary" {message} onclick={restart}>Restart now</WorkButton>
    </div>
  {/if}
</div>

<style>
  .whole-page {
    position: relative;
  }
  .glow {
    position: absolute;
    inset: 0;
    background: radial-gradient(
      50% 50% at 50% 50%,
      color-mix(in srgb, var(--accent) 11%, transparent),
      transparent
    );
    pointer-events: none;
    animation: glow 0.9s;
  }
  @keyframes glow {
    from {
      opacity: 0;
    }
  }
  /* The tabs go to the top, then what you must know, then the name */
  .asleep > :global(*) {
    order: -1;
  }
  .asleep > :global(.tabs) {
    order: -2;
  }
  .asleep > :global(.head) {
    order: 0;
  }
  .asleep:has(> :global(.notice)) {
    --help-top: 0;
  }
  .body {
    display: contents;
  }
  .stale {
    position: sticky;
    bottom: 0;
    z-index: 4;
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 10px 10px 16px;
    background: color-mix(in srgb, var(--warn) 10%, var(--side));
    border: 1px solid color-mix(in srgb, var(--warn) 45%, transparent);
    border-radius: 14px;
    box-shadow: 0 -6px 24px var(--shade);
  }
  .stale > :global(.icon) {
    color: var(--warn);
  }
</style>
