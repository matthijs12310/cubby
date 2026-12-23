<!-- One button that puts the listener of "join to start" on your Railway account. The first time you approve it on
     Railway, in another tab. The steps are in dashboard/railway.py. -->
<script module>
  import { api } from "../lib/api.js";

  /** Are you logged in with Railway? null: not known yet. */
  let isConnected = $state(null);

  /** Ask it before this opens, so it opens in one go. */
  export const lookForRailway = () =>
    api("GET", "/api/railway").then(
      (answer) => {
        isConnected = answer.connected;
        return answer;
      },
      () => {
        isConnected ??= false;
      },
    );
</script>

<script>
  import { wait } from "../lib/api.js";
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";
  import MessageLine from "./MessageLine.svelte";
  import Pane from "./Pane.svelte";
  import WorkButton from "./WorkButton.svelte";

  let {
    address = "",
    /** Gives the id of the server. In the wizard it may have to be made first. */
    serverId,
    /** Gets the changed server. */
    onconnected,
  } = $props();

  const message = new Message();
  /** "start", "approve" (you are on Railway) or "make" (Railway is making the address) */
  let step = $state("start");
  let link = $state("");
  /** Goes up when you stop it, or when this goes away. */
  let round = 0;
  $effect(() => {
    lookForRailway();
    return () => (round += 1);
  });

  async function makeAddress() {
    const { server } = await api("POST", `/api/mc/servers/${await serverId()}/railway`);
    onconnected(server);
  }

  async function repair(_, busy) {
    message.clear();
    busy();
    try {
      await makeAddress();
    } catch (error) {
      await lookForRailway(); // Railway may not know you any more
      throw error;
    }
  }

  async function connect() {
    message.clear();
    const thisRound = (round += 1);
    // Open the tab during the click, or the browser blocks it as a popup.
    const tab = isConnected ? null : window.open("", "_blank");
    try {
      if (!isConnected) {
        link = "";
        step = "approve";
        const { url } = await api("POST", "/api/railway/login", { origin: location.origin });
        if (thisRound !== round) return tab?.close();
        link = url;
        if (tab) {
          tab.opener = null;
          tab.location = url;
        }
        if (!(await isApproved(() => thisRound === round))) return;
      }
      step = "make";
      await makeAddress();
    } catch (error) {
      if (!link) tab?.close();
      if (thisRound === round) message.error(error.message);
      await lookForRailway();
    } finally {
      if (thisRound === round) step = "start";
    }
  }

  /** Asks again and again. False when you stopped it. */
  async function isApproved(goesOn) {
    while (goesOn()) {
      await wait(1500);
      const answer = await lookForRailway();
      if (!goesOn()) return false;
      if (answer?.connected) return true;
      if (answer && !answer.waiting) throw new Error("Railway is not connected. Try again.");
    }
    return false;
  }

  function stop() {
    round += 1;
    step = "start";
  }
</script>

{#if isConnected !== null}
  <div class="connect" transition:openDown>
    {#if address && isConnected && step === "start"}
      <WorkButton class="compact" icon="undo" {message} onclick={repair}>Repair</WorkButton>
    {:else}
      <Pane position={["start", "approve", "make"].indexOf(step)} role="status">
        <div class="stage">
          {#if step === "start"}
            <button type="button" class="btn primary" onclick={connect}
              ><Icon name={isConnected ? "link" : "full"} size={16} />{isConnected
                ? "Make the address"
                : "Connect Railway"}</button
            >
            {#if !isConnected}<span class="dim small">Free account, one time</span>{/if}
          {:else}
            <cube-load size="44"></cube-load>
            <b>{step === "approve" ? "Approve it on Railway" : "Making the address"}</b>
            {#if step === "approve"}
              <div class="row">
                {#if link}
                  <a class="btn compact" href={link} target="_blank" rel="noopener"
                    ><Icon name="full" size={16} />Open again</a
                  >
                {/if}
                <button type="button" class="btn compact" onclick={stop}>Cancel</button>
              </div>
            {/if}
          {/if}
        </div>
      </Pane>
    {/if}
    <MessageLine message={message.current} />
  </div>
{/if}

<style>
  .connect {
    display: grid;
    justify-items: start;
    gap: 10px;
  }
  .connect > :global(div) {
    width: 100%;
  }
  .stage {
    display: grid;
    justify-items: center;
    gap: 10px;
    padding: 14px 0;
    text-align: center;
  }
</style>
