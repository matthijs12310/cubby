<!-- Under "Join address": can players with Bedrock join this Java server? They get an address of their own. -->
<script>
  import CopyButton from "../../components/CopyButton.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Setting from "../../components/Setting.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import Switch from "../../components/Switch.svelte";
  import { api, wait } from "../../lib/api.js";
  import { bedrockAddress } from "../../lib/minecraft.js";
  import { openDown } from "../../lib/motion.svelte.js";
  import { loadServers } from "../../lib/servers.svelte.js";
  import { changeSettings, saveSettings } from "../../lib/settings.svelte.js";
  import { wizard } from "../../wizard/wizard.svelte.js";

  let { server } = $props();

  /** The switch was just pressed: an older problem does not count any more. */
  let isAsking = $state(false);
  /** A problem that the server does not remember, like a connection that does not work. */
  let failure = $state("");

  const isConnected = $derived(server.address === "playit" && !!server.playit_address);
  const address = $derived(bedrockAddress(server));
  const problem = $derived(isAsking ? "" : failure || server.playit_bedrock_problem || "");
  const isWaiting = $derived(server.bedrock && !address && !problem);
  const waitingId = $derived(isConnected && isWaiting && !isAsking ? server.id : "");

  $effect(() => {
    if (!waitingId) return;
    let isStopped = false;
    follow(waitingId, () => isStopped);
    return () => (isStopped = true);
  });

  async function follow(id, isStopped) {
    while (!isStopped()) {
      await wait(2500);
      if (isStopped() || document.hidden) continue;
      await ask(id, "check", isStopped);
    }
  }

  /** `action` is "connect" (try again) or "check". */
  async function ask(id, action, isStopped = () => false) {
    try {
      const answer = await api("POST", `/api/mc/servers/${id}/playit/${action}`);
      if (isStopped()) return;
      const isFine = ["ready", "pending", "waiting"].includes(answer.step);
      failure = isFine ? "" : answer.problem || "Look at playit.gg under Connections";
      await loadServers();
    } catch (error) {
      if (!isStopped() && action === "connect") failure = error.message;
    }
  }

  async function change(isOn) {
    failure = "";
    isAsking = isOn;
    changeSettings(server, { bedrock: isOn });
    await saveSettings();
    if (isOn) await ask(server.id, "connect");
    isAsking = false;
  }
</script>

<Setting icon="phone" name="Bedrock players too">
  {#if isConnected}
    <Switch isOn={server.bedrock} onchange={change} />
  {:else}
    <button type="button" class="btn compact needs" onclick={() => wizard.openForAddress(server)}
      >Needs playit.gg</button
    >
  {/if}
</Setting>
{#if isConnected && server.bedrock}
  <div class="bedrock" transition:openDown>
    {#if address}
      <CopyButton text={address} />
      <span class="dim small">Port 19132</span>
    {:else if problem}
      <MessageLine message={{ text: problem, isError: true }} />
      <button type="button" class="btn compact" onclick={() => change(true)}>Try again</button>
    {:else}
      <Spinner /><span class="dim small">Making the address</span>
    {/if}
  </div>
{/if}

<style>
  .needs {
    margin-left: auto;
  }
  .bedrock {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    min-height: 44px;
    padding-left: 28px;
  }
</style>
