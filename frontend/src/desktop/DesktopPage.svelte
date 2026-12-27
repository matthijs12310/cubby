<!-- A desktop: its screen, and the settings next to it. -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import { askStopDesktop } from "../lib/ask-power.js";
  import { ask } from "../lib/bubble.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { smoothSize } from "../lib/motion.svelte.js";
  import { desktopPower } from "../lib/power.js";
  import { statusColor } from "../lib/text.js";
  import {
    canForceStop,
    iconOf,
    isDevbox,
    isStopping,
    startDesktop,
    stopDesktop,
    systemName,
  } from "../lib/desktops.svelte.js";
  import Connect from "./Connect.svelte";
  import Machine from "./Machine.svelte";
  import RemoteDesktop from "./RemoteDesktop.svelte";
  import SavedFiles from "./SavedFiles.svelte";
  import Screen from "./Screen.svelte";
  import { statusText } from "./status-text.js";

  let { desktop } = $props();

  const { id, state: now } = $derived(desktop);
  const color = $derived(statusColor(now.status));
  const power = $derived(desktopPower(now, isStopping(id)));
  const text = $derived(
    data.desktopsProblem || isDevbox(desktop)
      ? statusText(now)
      : `${statusText(now)}, ${systemName(desktop)}`,
  );

  /** The small button next to the cube. */
  const endNow = $derived.by(() => {
    if (power.power === "starting") return { label: "Stop", press: () => run(() => stopDesktop(id)) };
    if (power.power === "stopping" && canForceStop(id)) return { label: "Force stop", press: forceStop };
    return null;
  });

  const message = new Message();
  const run = (work) => work().catch((error) => message.error(error.message));

  async function stop(button) {
    if (await askStopDesktop(desktop, button)) run(() => stopDesktop(id));
  }

  async function forceStop(event) {
    const isSure = await ask(
      event.currentTarget,
      "Force stop?",
      "Files that are being saved are lost.",
      "Force stop",
      "Wait",
    );
    if (isSure) run(() => stopDesktop(id, { force: true }));
  }

  let buttons = $state();
  smoothSize(
    () => buttons,
    "width",
    () => [power.power, endNow?.label],
  );
</script>

<div class="whole-page">
  <header class="head">
    <span class="tile {color}"><Icon name={iconOf(desktop)} size={22} /></span>
    <div class="who">
      <h1 class="one-line" title={desktop.name}>{desktop.name}</h1>
      <span class="row dim status"><i class="dot {color}"></i><FadingText class="one-line" {text} /></span>
    </div>
    <div class="row actions" bind:this={buttons} inert={!data.areDesktopsReal}>
      <PowerButton id="desktop {id}" {...power} onstart={() => run(() => startDesktop(id))} onstop={stop} />
      {#if endNow}
        <button
          type="button"
          class="btn square danger"
          title={endNow.label}
          aria-label={endNow.label}
          onclick={endNow.press}><Icon name="x" size={16} /></button
        >
      {/if}
    </div>
    {#if now.status === "running"}
      <a
        class="btn square new-tab"
        href="/desktops/{id}/view"
        target="_blank"
        rel="noopener"
        title="Open in a new tab"
        aria-label="Open in a new tab"><Icon name="full" /></a
      >
    {/if}
    <HelpButton />
  </header>
  <MessageLine message={message.current} />

  <div class="split" inert={!data.areDesktopsReal}>
    <Screen {desktop} />
    <div class="vitals">
      <Machine {desktop} />
      {#if isDevbox(desktop)}<Connect {desktop} />{:else}<RemoteDesktop {desktop} />{/if}
      <SavedFiles {desktop} />
    </div>
  </div>
</div>

<style>
  .new-tab {
    animation: up 0.3s var(--ease);
  }
  .vitals {
    height: calc(100dvh - 114px);
  }
  @media (max-width: 760px) {
    .vitals {
      height: auto;
    }
  }
</style>
