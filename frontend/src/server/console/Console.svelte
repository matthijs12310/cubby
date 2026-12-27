<!-- The log of the server and a line for commands. Next to it: who plays, and how busy the machine is. -->
<script>
  import { onMount, untrack } from "svelte";
  import FadingText from "../../components/FadingText.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import { api, wait } from "../../lib/api.js";
  import { Message } from "../../lib/message.svelte.js";
  import { openAfter } from "../../lib/opening.js";
  import { beforeKept } from "../../lib/remember.js";
  import { screen } from "../../lib/screen.svelte.js";
  import { logs } from "../../lib/servers.svelte.js";
  import { followLog } from "./follow-log.js";
  import { LogView } from "./log-view.js";
  import Vitals from "./Vitals.svelte";

  let { server } = $props();

  const id = $derived(server.id);
  const isRunningOrStarting = $derived(["running", "starting"].includes(server.state.status));
  const hasLog = $derived(server.state.status !== "stopped" && screen.isVisible);

  /** On a phone. When it went wrong, the log says why. */
  let isOpen = $state(untrack(() => server.state.status === "error"));

  let card;

  function toggleLog() {
    isOpen = !isOpen;
    // When it is open, the field for commands is on the screen too.
    if (isOpen) setTimeout(() => card?.scrollIntoView({ block: "end", behavior: "smooth" }), 330);
  }

  let element;
  let view = $state.raw();

  onMount(() => {
    const serverId = id;
    view = new LogView(element, logs[serverId]?.text);
    /** So it is there at once the next time. */
    const keepLog = () => logs[serverId] && (logs[serverId].text = view.text);
    const stop = beforeKept(keepLog);
    return () => {
      stop();
      keepLog();
      view.destroy();
    };
  });

  $effect(() => {
    if (!view || !hasLog) return;
    const follower = followLog(id, view);
    openAfter(Promise.race([follower.isStarted, wait(1000)])); // an empty log gives no answer yet
    return follower.stop;
  });

  let command = $state("");
  const message = new Message();

  async function sendCommand(event) {
    event.preventDefault();
    const cmd = command.trim().replace(/^\//, "");
    if (!cmd) return;
    command = "";
    try {
      await api("POST", `/api/mc/servers/${id}/cmd`, { cmd });
    } catch (error) {
      message.error(error.message);
    }
  }
</script>

<div class="split" data-tab-body>
  <div class={["console", { open: isOpen }]} bind:this={card}>
    <!-- Only on phones: there the log is small until you open it. -->
    <button type="button" class="title" aria-expanded={isOpen} onclick={toggleLog}>
      <Icon name="code" /><b>Log</b><i class="arrow"></i>
    </button>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
    <pre class="log" aria-live="off" bind:this={element}></pre>
    <!-- Only while the log is empty -->
    <div class="hint">
      <Icon name="code" size={40} />
      <FadingText
        text={server.state.status === "stopped" ? "Start the server to see its log" : "Waiting for the log"}
      />
    </div>
    <MessageLine message={message.current} />
    <form autocomplete="off" onsubmit={sendCommand}>
      <input
        type="text"
        placeholder="Command"
        aria-label="Command"
        spellcheck="false"
        disabled={!isRunningOrStarting}
        bind:value={command}
        oninput={() => message.clear()}
      />
      <button type="submit" aria-label="Send"><Icon name="send" /></button>
    </form>
  </div>
  <Vitals {server} />
</div>

<style>
  .console {
    position: relative;
    display: flex;
    flex-direction: column;
    height: calc(100dvh - 170px - var(--notice, 0px) - var(--restart, 0px));
    min-height: 340px;
    overflow: hidden;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
    transition: height 0.3s var(--ease);
  }
  .console > :global(.message) {
    border-radius: 0;
  }
  .title {
    display: none;
  }
  .log {
    flex: 1;
    padding: 14px 16px;
    overflow: auto;
    color: var(--log-text);
    font: 13px/1.6 var(--mono);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .hint {
    position: absolute;
    inset: 0 0 46px;
    display: grid;
    place-content: center;
    justify-items: center;
    gap: 12px;
    color: var(--dim);
    opacity: 0;
    /* Really gone, or Safari scrolls the page instead of the log below it. */
    visibility: hidden;
    pointer-events: none;
    transition:
      opacity 0.3s,
      visibility 0.3s;
  }
  .log:empty + .hint {
    visibility: visible;
    opacity: 1;
  }
  form {
    display: flex;
    border-top: 1px solid var(--line);
  }
  input {
    flex: 1;
    height: 46px;
    padding: 0 16px;
    font: 13.5px var(--mono);
    background: none;
    border: 0;
    outline-offset: -3px;
  }
  input:disabled {
    cursor: not-allowed;
  }
  button {
    display: grid;
    place-items: center;
    width: 52px;
    color: var(--accent);
  }
  @media (max-width: 760px) {
    /* First who plays and how it runs, then a few lines of the log and the field for commands */
    .console {
      order: 1;
      flex: none;
      scroll-margin-bottom: 100px; /* the menu */
      height: auto;
      min-height: 0;
    }
    .title {
      display: flex;
      align-items: center;
      gap: 10px;
      width: auto;
      min-height: 50px;
      padding: 0 18px 0 16px;
      color: var(--ink);
      font-size: 16px;
    }
    .title > :global(.icon) {
      color: var(--dim);
    }
    .title > .arrow {
      margin-left: auto;
      transform: translateY(-2px) rotate(45deg);
      transition: transform 0.3s var(--ease);
    }
    .open .title > .arrow {
      transform: translateY(2px) rotate(-135deg);
    }
    .log {
      flex: none;
      height: 96px;
      padding: 2px 16px 12px;
      font-size: 12px;
      transition: height 0.36s var(--ease);
    }
    .open .log {
      height: 52dvh;
    }
    .hint {
      inset: 40px 0 46px;
      gap: 6px;
    }
    .hint > :global(.icon) {
      display: none;
    }
    .open .hint > :global(.icon) {
      display: block;
    }
    input {
      font-size: 16px;
    }
  }
  /* An iPhone zooms in on smaller fields */
  @supports (-webkit-touch-callout: none) {
    @media (max-width: 760px) {
      input {
        font-size: 18px;
      }
    }
  }
</style>
