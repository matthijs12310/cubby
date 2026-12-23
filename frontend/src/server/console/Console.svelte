<!-- The log of the server and a line for commands. Next to it: who plays, and how busy the machine is. -->
<script>
  import { onMount } from "svelte";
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
  <div class="console">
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
    height: calc(100dvh - 170px);
    min-height: 340px;
    overflow: hidden;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
  }
  .console > :global(.message) {
    padding: 0 16px 10px;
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
    pointer-events: none;
    transition: opacity 0.3s;
  }
  .log:empty + .hint {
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
    .console {
      height: 60dvh;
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
