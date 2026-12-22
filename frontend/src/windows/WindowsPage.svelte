<!-- The Windows VPS: its screen, and the settings next to it. -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import HelpButton from "../components/HelpButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { smoothSize } from "../lib/motion.svelte.js";
  import { windowsPower } from "../lib/power.js";
  import { statusColor } from "../lib/text.js";
  import { canForceStop, startWindows, stopWindows } from "../lib/windows.svelte.js";
  import Machine from "./Machine.svelte";
  import RemoteDesktop from "./RemoteDesktop.svelte";
  import SavedFiles from "./SavedFiles.svelte";
  import Screen from "./Screen.svelte";
  import { statusText } from "./status-text.js";

  const windows = $derived(data.windows ?? { status: "stopped" });
  const color = $derived(statusColor(windows.status));
  const power = $derived(windowsPower(windows, data.windowsStopping));
  const text = $derived(data.windowsProblem || (data.windows ? statusText(windows) : ""));

  /** The small button next to the cube. */
  const endNow = $derived.by(() => {
    if (power.power === "starting") return { label: "Stop", press: () => run(stopWindows) };
    if (power.power === "stopping" && canForceStop()) return { label: "Force stop", press: forceStop };
    return null;
  });

  const message = new Message();
  const run = (work) => work().catch((error) => message.error(error.message));

  async function forceStop(event) {
    const isSure = await ask(
      event.currentTarget,
      "Force stop?",
      "Files that are being saved are lost.",
      "Force stop",
      "Wait",
    );
    if (isSure) run(() => stopWindows({ force: true }));
  }

  let buttons = $state();
  smoothSize(
    () => buttons,
    "width",
    () => [power.power, endNow?.label],
  );
</script>

<div class="fillv">
  <header class="head">
    <span class="ki {color}"><Icon name="monitor" size={22} /></span>
    <div class="who">
      <h1>Windows</h1>
      <span class="f dim st"><i class="dot {color}"></i><FadingText class="cut" {text} /></span>
    </div>
    <div class="f act" bind:this={buttons} inert={!data.isWindowsReal}>
      {#if data.windows}
        <PowerButton id="win" {...power} onstart={() => run(startWindows)} onstop={() => run(stopWindows)} />
        {#if endNow}
          <button
            type="button"
            class="btn sq danger"
            title={endNow.label}
            aria-label={endNow.label}
            onclick={endNow.press}><Icon name="x" size={16} /></button
          >
        {/if}
      {/if}
    </div>
    {#if windows.status === "running"}
      <a
        class="btn sq new-tab"
        href="/win/view"
        target="_blank"
        rel="noopener"
        title="Open in a new tab"
        aria-label="Open in a new tab"><Icon name="full" /></a
      >
    {/if}
    <HelpButton />
  </header>
  <MessageLine message={message.current} />

  <div class="split" inert={!data.isWindowsReal}>
    <Screen {windows} />
    <div class="vit">
      <Machine {windows} />
      <RemoteDesktop {windows} />
      <SavedFiles {windows} />
    </div>
  </div>
</div>

<style>
  .new-tab {
    animation: up 0.3s var(--ease);
  }
  .vit {
    height: calc(100dvh - 114px);
  }
  @media (max-width: 760px) {
    .vit {
      height: auto;
    }
  }
</style>
