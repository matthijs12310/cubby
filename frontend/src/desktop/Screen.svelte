<!-- The screen of a desktop, or what it is doing now. -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { api } from "../lib/api.js";
  import { iconOf, isDevbox } from "../lib/desktops.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { fadeIn, openDown, smoothSize } from "../lib/motion.svelte.js";
  import { refresh } from "../lib/refresh.js";

  let { desktop } = $props();

  const { state: now } = $derived(desktop);

  const isOn = $derived(now.status === "running");
  const text = $derived(
    {
      starting: now.step || "Starting",
      saving: "Saving your files",
      error: now.error || "Try it again",
    }[now.status] ?? "Off",
  );
  /** An empty frame is white, so it only shows when its page is there. */
  let isLoaded = $state(false);
  $effect(() => {
    if (!isOn) isLoaded = false;
  });
  const message = new Message();

  // On a phone it is less high when it is off.
  let element = $state();
  smoothSize(
    () => element,
    "height",
    () => isOn,
  );

  /** Modal has no room in Europe now. */
  async function startAnywhere(button, busy) {
    busy();
    await api("POST", `/api/desktops/${desktop.id}/anywhere`);
    refresh();
  }
</script>

<div class={["screen", { terminal: isDevbox(desktop), empty: !isOn }]} bind:this={element}>
  <!-- An open desktop keeps it on, so it is only there while you look at it. -->
  {#if isOn && data.areDesktopsReal}
    {#if !isLoaded}<div class="off" out:fadeIn><cube-load size="40"></cube-load></div>{/if}
    <iframe
      class={{ loaded: isLoaded }}
      onload={() => (isLoaded = true)}
      title={desktop.name}
      allow="clipboard-read; clipboard-write"
      src="/desktops/{desktop.id}/view?embed=1"
      transition:fadeIn
    ></iframe>
  {/if}
  {#if !isOn}
    <div class="off" transition:fadeIn>
      <Icon name={iconOf(desktop)} size={48} />
      {#if now.status === "error"}
        <Notice kind="bad" title="It did not start" {text} />
      {:else}<span role="status"><FadingText {text} /></span>{/if}
      {#if now.status === "starting" && now.ask}
        <div transition:openDown>
          <WorkButton class="primary" icon="send" {message} onclick={startAnywhere}>Start anywhere</WorkButton
          >
        </div>
      {/if}
      <MessageLine message={message.current} />
    </div>
  {/if}
</div>

<style>
  .screen {
    position: relative;
    display: grid;
    height: calc(100dvh - 114px);
    min-height: 340px;
    overflow: hidden;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
  }
  iframe {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    border: 0;
    opacity: 0;
    transition: opacity 0.3s;
  }
  .loaded {
    opacity: 1;
  }
  /* What comes and what goes away are at the same place */
  .off {
    grid-area: 1 / 1;
    display: grid;
    justify-items: center;
    gap: 12px;
    margin: auto;
    padding: 20px;
    color: var(--dim);
    text-align: center;
  }
  @media (max-width: 760px) {
    .screen {
      height: auto;
      min-height: 0;
      aspect-ratio: 16/10;
    }
    .terminal {
      height: 62dvh;
      aspect-ratio: auto;
    }
    /* Nothing to see: the settings under it come first */
    .empty {
      height: auto;
      min-height: 168px;
      aspect-ratio: auto;
    }
  }
</style>
