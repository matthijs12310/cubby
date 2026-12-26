<!-- In the bubble: your passkeys, and logging out everywhere else. -->
<script>
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";
  import {
    addPasskey,
    canUsePasskeys,
    deletePasskey,
    loadPasskeys,
    logOutOthers,
    startAdding,
  } from "../lib/passkeys.js";
  import { screen } from "../lib/screen.svelte.js";
  import { logOut } from "../lib/service-worker.js";
  import { shortDate } from "../lib/text.js";
  import Icon from "./Icon.svelte";
  import MessageLine from "./MessageLine.svelte";
  import WorkButton from "./WorkButton.svelte";

  let { passkeys: before } = $props();

  const message = new Message();
  // svelte-ignore state_referenced_locally
  let passkeys = $state(before);
  let passphrase = $state("");
  let button = $state();

  /** What the passphrase is for: "add", or the passkey to delete. */
  let wanted = $state.raw(null);

  /** Set when the passphrase was right: then your device can make the new one. */
  let start = $state.raw(null);

  function want(what) {
    message.clear();
    start = null;
    passphrase = "";
    wanted = what;
  }

  async function goOn(_, busy) {
    message.clear();
    if (!passphrase) return false;
    busy();
    return wanted === "add" ? add() : remove(wanted);
  }

  async function add() {
    start ??= await startAdding(passphrase);
    try {
      if (!(await addPasskey(start))) return false; // it can be tried again
    } catch (error) {
      start = null;
      throw error;
    }
    passkeys = await loadPasskeys();
    want(null);
    message.show("You can log in with it now");
  }

  async function remove({ id }) {
    await deletePasskey(id, passphrase);
    passkeys = passkeys.filter((passkey) => passkey.id !== id);
    want(null);
    message.show("Deleted");
  }

  async function others(_, busy) {
    message.clear();
    busy();
    await logOutOthers();
    message.show("Only this browser is logged in now");
  }

  const iconOf = (name) => (["iPhone", "iPad", "Android", "Phone"].includes(name) ? "phone" : "monitor");
</script>

<div class="security">
  <div>
    <b>Passkeys</b>
    <p class="dim small">Log in with your face, finger or PIN. Your passphrase works too.</p>
  </div>
  {#each passkeys as passkey (passkey.id)}
    <div class="passkey" transition:openDown>
      <Icon name={iconOf(passkey.name)} size={18} /><span class="grow">{passkey.name}</span>
      <span class="dim small">{shortDate(passkey.made)}</span>
      <button
        type="button"
        class="delete"
        aria-label="Delete the passkey of {passkey.name}"
        title="Delete"
        onclick={() => want(passkey)}><Icon name="x" size={16} /></button
      >
    </div>
  {/each}
  {#if wanted}
    {#key wanted}
      <form
        transition:openDown
        onsubmit={(event) => {
          event.preventDefault();
          button.querySelector("button").click();
        }}
      >
        <!-- svelte-ignore a11y_autofocus -->
        <input
          class="field"
          type="password"
          placeholder="Your passphrase"
          aria-label="Your passphrase"
          autocomplete="current-password"
          autofocus
          bind:value={passphrase}
        />
        <span bind:this={button}
          ><WorkButton class={wanted === "add" ? "primary" : "danger"} {message} onclick={goOn}
            >{wanted === "add" ? "Add" : "Delete"}</WorkButton
          ></span
        >
      </form>
    {/key}
  {:else if canUsePasskeys}
    <button type="button" class="btn" onclick={() => want("add")}
      ><Icon name="plus" size={16} />Add a passkey</button
    >
  {/if}
  <WorkButton icon="out" {message} onclick={others}>Log out everywhere else</WorkButton>
  {#if screen.isPhone}
    <!-- Computers have this in the menu on the left. -->
    <button type="button" class="btn" onclick={logOut}><Icon name="out" size={16} />Log out</button>
  {/if}
  <MessageLine message={message.current} />
</div>

<style>
  .security {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .security > :global(.btn) {
    width: 100%;
  }
  p {
    margin: 4px 0 0;
  }
  .passkey {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 32px;
  }
  .delete {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    color: var(--dim);
    border-radius: 8px;
  }
  .delete:hover {
    color: var(--stop);
    background: var(--soft);
  }
  form {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  form .field {
    flex: 1;
    height: 42px;
    margin: 0;
    min-width: 0;
  }
  form :global(.btn) {
    height: 42px;
    margin: 0;
  }
</style>
