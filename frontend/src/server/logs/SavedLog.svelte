<!-- One saved log: find words in it, copy it or download it. -->
<script>
  import CopyIconButton from "../../components/CopyIconButton.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import { Message } from "../../lib/message.svelte.js";
  import { fadeIn } from "../../lib/motion.svelte.js";
  import { readLog } from "./saved-logs.js";

  let { server, log } = $props();

  let text = $state.raw(null);
  let typed = $state("");
  const message = new Message();

  $effect(() => {
    readLog(server.id, log).then(
      (all) => (text = all),
      (error) => message.error(error.message, { stays: true }),
    );
  });

  const shown = $derived.by(() => {
    const words = typed.trim().toLowerCase();
    if (!words || !text) return text;
    return text
      .split("\n")
      .filter((line) => line.toLowerCase().includes(words))
      .join("\n");
  });

  /** The end is what you want to see first. New lines do not move it when you read higher up. */
  let isAtEnd = true;
  const stayAtEnd = (element) => {
    void shown;
    if (isAtEnd) element.scrollTop = element.scrollHeight;
  };
  const look = ({ currentTarget: { scrollTop, clientHeight, scrollHeight } }) =>
    (isAtEnd = scrollHeight - scrollTop - clientHeight < 24);
</script>

<div class="saved-log">
  <div class="row top">
    <label class="find">
      <Icon name="search" size={16} />
      <input
        type="text"
        placeholder="Find"
        aria-label="Find in this log"
        spellcheck="false"
        bind:value={typed}
      />
    </label>
    <CopyIconButton text={shown ?? ""} label="Copy" title="Copy" what="Log" />
    <a
      class="btn square"
      href="/api/mc/servers/{server.id}/logs/{log.name}?download=1"
      download
      title="Download"
      aria-label="Download"><Icon name="save" size={16} /></a
    >
  </div>
  <MessageLine message={message.current} />
  {#if text === null}
    <div class="middle">
      {#if !message.current}<Spinner />{/if}
    </div>
  {:else if !shown}
    <div class="middle">{typed ? "Not in this log" : "This log is empty"}</div>
  {:else}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
    <pre tabindex="0" in:fadeIn onscroll={look} {@attach stayAtEnd}>{shown}</pre>
  {/if}
</div>

<style>
  .saved-log {
    display: flex;
    flex-direction: column;
    height: calc(100dvh - 170px - var(--notice, 0px) - var(--restart, 0px));
    min-height: 340px;
    overflow: hidden;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
  }
  .top {
    gap: 8px;
    padding: 8px;
    border-bottom: 1px solid var(--line);
  }
  .find {
    flex: 1;
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    padding-left: 10px;
    color: var(--dim);
  }
  input {
    flex: 1;
    min-width: 0;
    height: 42px;
    color: var(--ink);
    background: none;
    border: 0;
    outline: 0;
  }
  pre {
    flex: 1;
    margin: 0;
    padding: 14px 16px;
    overflow: auto;
    color: var(--log-text);
    font: 13px/1.6 var(--mono);
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .middle {
    flex: 1;
    display: grid;
    place-content: center;
    color: var(--dim);
  }
  @media (max-width: 760px) {
    .saved-log {
      height: calc(100dvh - 240px - var(--addresses, 0px) - var(--notice, 0px) - var(--restart, 0px));
    }
    pre {
      padding: 12px;
      font-size: 12px;
    }
    input {
      font-size: 16px;
    }
  }
</style>
