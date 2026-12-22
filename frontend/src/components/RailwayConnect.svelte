<!-- One button that puts the listener of "join to start" on your Railway account. The first time you paste a token.
     The steps are in dashboard/railway.py. -->
<script>
  import { api } from "../lib/api.js";
  import { Message } from "../lib/message.svelte.js";
  import Icon from "./Icon.svelte";
  import MessageLine from "./MessageLine.svelte";
  import Path from "./Path.svelte";
  import WorkButton from "./WorkButton.svelte";

  let {
    address = "",
    /** Gives the id of the server. In the wizard it may have to be made first. */
    serverId,
    /** Gets the changed server. */
    onconnected,
  } = $props();

  const TOKENS = "https://railway.com/account/tokens";
  const message = new Message();
  let key = $state("");
  /** null: not known yet. */
  let hasKey = $state(null);

  const look = () =>
    api("GET", "/api/railway").then(
      ({ connected }) => (hasKey = connected),
      () => (hasKey = false),
    );
  $effect(() => {
    look();
  });

  async function connect(button, busy) {
    message.clear();
    busy();
    try {
      const { server } = await api("POST", `/api/mc/servers/${await serverId()}/railway`, {
        key: key.trim(),
      });
      hasKey = true;
      key = "";
      onconnected(server);
    } catch (error) {
      await look(); // Railway may not accept the token any more
      throw error;
    }
  }
</script>

{#if hasKey !== null}
  <div class="connect">
    {#if !hasKey}
      <Path
        steps={[
          ["Make a free account", "On railway.com"],
          ["Make a token", "Any name, your own workspace"],
          ["Paste it here", "One time, for all your servers"],
        ]}
      />
      <a class="btn compact" href={TOKENS} target="_blank" rel="noopener"
        ><Icon name="full" size={16} />Open Railway</a
      >
      <input
        class="field"
        type="password"
        placeholder="Token"
        aria-label="Railway token"
        autocomplete="off"
        spellcheck="false"
        bind:value={key}
      />
    {/if}
    {#if !hasKey || !address}
      <WorkButton class="primary" {message} disabled={!hasKey && !key.trim()} onclick={connect}>
        Make the address
      </WorkButton>
    {:else}
      <WorkButton class="compact" icon="undo" {message} onclick={connect}>Repair</WorkButton>
    {/if}
    <MessageLine message={message.current} />
  </div>
{/if}

<style>
  .connect {
    display: grid;
    justify-items: center;
    gap: 12px;
  }
  .field {
    width: min(330px, 100%);
  }
</style>
