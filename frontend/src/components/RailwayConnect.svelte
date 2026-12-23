<!-- One button that puts the listener of "join to start" on your Railway account. The first time you approve it on
     Railway, in another tab. The steps are in dashboard/railway.py. -->
<script module>
  import { api } from "../lib/api.js";

  /** Are you logged in with Railway? null: not known yet. */
  let isConnected = $state(null);

  /** Ask it before this opens, so it opens in one go. No answer says nothing about the login. */
  export const lookForRailway = () =>
    api("GET", "/api/railway").then(
      (answer) => {
        isConnected = answer.connected;
        return answer;
      },
      () => null,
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

  const STEPS = ["start", "approve", "make", "done"];
  const message = new Message();
  /** What it does now: "approve" (you are on Railway), "make" (Railway is making the address), or "" */
  let work = $state("");
  const step = $derived(work || (address && isConnected ? "done" : "start"));
  let link = $state("");
  let isOpened = $state(false);
  /** Goes up when you stop it, or when this goes away. */
  let round = 0;
  $effect(() => {
    look(round);
    return () => (round += 1);
  });

  async function look(thisRound) {
    let answer;
    while (!(answer = await lookForRailway()) && thisRound === round) await wait(2000);
    // You were already on Railway when this page was loaded again: go on with it.
    if (answer?.waiting && !answer.connected && !address && !work && thisRound === round) {
      link = answer.link;
      isOpened = true;
      run(() => {});
    }
  }

  async function makeAddress() {
    const id = await serverId();
    for (let tries = 1; ; tries += 1) {
      try {
        const { server } = await api("POST", `/api/mc/servers/${id}/railway`);
        return onconnected(server);
      } catch (error) {
        // A phone that sleeps loses the answer, but the work goes on. Asking again gives the same address.
        if (!(error instanceof TypeError) || tries === 4) throw error;
        await wait(1500);
      }
    }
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

  function connect() {
    if (isConnected) return run();
    // Open the tab during the click, or the browser blocks it as a popup.
    const tab = window.open("", "_blank");
    if (tab) tab.document.documentElement.style.background = "#121312";
    link = "";
    isOpened = !!tab;
    return run(async (goesOn) => {
      try {
        const { url } = await api("POST", "/api/railway/login", { origin: location.origin });
        if (!goesOn()) {
          tab?.close();
          return forgetLogin();
        }
        link = url;
        if (tab) {
          tab.opener = null;
          tab.location = url;
        }
      } catch (error) {
        tab?.close();
        throw error;
      }
    });
  }

  /** `openRailway`: only when you are not logged in there yet. */
  async function run(openRailway) {
    message.clear();
    const thisRound = (round += 1);
    const goesOn = () => thisRound === round;
    try {
      if (openRailway) {
        work = "approve";
        await openRailway(goesOn);
        if (!(await isApproved(goesOn))) return;
      }
      work = "make";
      await makeAddress();
    } catch (error) {
      await lookForRailway();
      if (goesOn()) message.error(error.message);
    } finally {
      if (goesOn()) work = "";
    }
  }

  /** Asks again and again. False when you stopped it. */
  async function isApproved(goesOn) {
    while (goesOn()) {
      await wait(1200);
      const answer = await lookForRailway();
      if (!goesOn()) return false;
      if (answer?.connected) return true;
      if (answer && !answer.waiting) throw new Error(answer.problem || "It took too long. Try again.");
    }
    return false;
  }

  const forgetLogin = () => api("DELETE", "/api/railway/login").catch(() => {});

  function stop() {
    round += 1;
    work = "";
    forgetLogin();
  }
</script>

{#if isConnected !== null}
  <div class="connect" transition:openDown>
    <Pane position={STEPS.indexOf(step)} watch={link} role="status">
      <div class="stage">
        {#if step === "start"}
          <button type="button" class="btn primary" onclick={connect}
            ><Icon name={isConnected ? "link" : "full"} size={16} />{isConnected
              ? "Make the address"
              : "Connect Railway"}</button
          >
          {#if !isConnected}<span class="dim small">Free account, one time</span>{/if}
        {:else if step === "done"}
          <WorkButton class="compact" icon="undo" {message} onclick={repair}>Repair</WorkButton>
        {:else}
          <cube-load size="44"></cube-load>
          <b>{step === "approve" ? "Approve it on Railway" : "Making the address"}</b>
          {#if step === "make"}
            <span class="dim small">Up to a minute</span>
          {:else}
            <div class="row">
              {#if link}
                <a class="btn compact" href={link} target="_blank" rel="noopener"
                  ><Icon name="full" size={16} />{isOpened ? "Open again" : "Open Railway"}</a
                >
              {/if}
              <button type="button" class="btn compact" onclick={stop}>Cancel</button>
            </div>
          {/if}
        {/if}
      </div>
    </Pane>
    <MessageLine message={message.current} />
  </div>
{/if}

<style>
  .connect {
    display: grid;
    justify-items: center;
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
