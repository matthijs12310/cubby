<!-- The saved logs, one for each time the server was on. -->
<script>
  import { untrack } from "svelte";
  import Icon from "../../components/Icon.svelte";
  import ListAndPage from "../../components/ListAndPage.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import { api } from "../../lib/api.js";
  import { data } from "../../lib/data.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { linkTo, open, page } from "../../lib/page.svelte.js";
  import { isOff } from "../../lib/power.js";
  import { openAfter } from "../../lib/opening.js";
  import { openOneByOne } from "../../lib/motion.svelte.js";
  import { screen } from "../../lib/screen.svelte.js";
  import { shortDate, timeBetween } from "../../lib/text.js";
  import SavedLog from "./SavedLog.svelte";

  let { server } = $props();

  const logs = $derived(data.savedLogs[server.id]);
  const isOn = $derived(!isOff(server.state.status));
  const message = new Message();

  const load = (id) =>
    api("GET", `/api/mc/servers/${id}/logs`).then(
      ({ logs }) => (data.savedLogs[id] = logs),
      (error) => message.error(error.message),
    );

  // While the server is on, its log grows. When it stops, the last lines come.
  $effect(() => {
    const { id } = server;
    if (!screen.isVisible) return;
    openAfter(load(id));
    const timer = isOn && setInterval(() => load(id), 15_000);
    return () => clearInterval(timer);
  });

  // The first time the list comes in a moment after the tab: then its parts come in here.
  let body = $state();
  const wasKnown = untrack(() => !!logs);
  $effect(() => {
    if (body && !wasKnown) openOneByOne(body.querySelector("[data-tab-body]"));
  });

  const picked = $derived(page.part === "last" ? (logs?.[0]?.name ?? "") : page.part); // see ServerHeader.svelte
  const items = $derived(
    (logs ?? []).map(({ name, start, end, went_wrong }) => ({
      id: name,
      name: shortDate(start),
      icon: went_wrong ? "alert" : "clock",
      isRed: went_wrong,
      detail: timeBetween(start, end),
    })),
  );
</script>

<MessageLine message={message.current} />
{#if logs}<div class="logs" bind:this={body}>
    {#if items.length}
      <ListAndPage
        title="Logs"
        {items}
        {picked}
        onpick={(name) => open(linkTo.server(server.id, "logs", name), { replace: !name })}
      >
        {#snippet children(name)}<SavedLog {server} log={logs.find((log) => log.name === name)} />{/snippet}
      </ListAndPage>
    {:else}
      <div class="empty" data-tab-body>
        <Icon name="log" size={40} />
        <span>The next start makes the first log</span>
      </div>
    {/if}
  </div>{/if}

<style>
  .logs {
    display: contents;
  }
  .empty {
    flex: 1;
    display: grid;
    place-content: center;
    justify-items: center;
    gap: 12px;
    min-height: 240px;
    color: var(--dim);
  }
</style>
