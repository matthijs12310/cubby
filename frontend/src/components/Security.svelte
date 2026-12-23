<!-- In the bubble: your passkeys, and logging out everywhere else. -->
<script>
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";
  import { addPasskey, canUsePasskeys, deletePasskey, loadPasskeys, logOutOthers } from "../lib/passkeys.js";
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
  let isAdding = $state(false);
  let passphrase = $state("");
  let addButton = $state();

  async function add(_, busy) {
    message.clear();
    if (!passphrase) return false;
    busy();
    if (!(await addPasskey(passphrase))) return false;
    passkeys = await loadPasskeys();
    passphrase = "";
    isAdding = false;
    message.show("You can log in with it now");
  }

  async function remove({ id }) {
    message.clear();
    try {
      await deletePasskey(id);
      passkeys = passkeys.filter((passkey) => passkey.id !== id);
    } catch (error) {
      message.error(error.message);
    }
  }

  async function others(_, busy) {
    message.clear();
    busy();
    await logOutOthers();
    message.show("Only this browser is logged in now");
  }

  const iconOf = (name) => (["iPhone", "iPad", "Android"].includes(name) ? "phone" : "monitor");
</script>

<div class="security">
  <div>
    <b>Passkeys</b>
    <p class="dim small">Log in with your face, finger or PIN. Your passphrase always works too.</p>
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
        onclick={() => remove(passkey)}><Icon name="x" size={16} /></button
      >
    </div>
  {/each}
  {#if canUsePasskeys}
    {#if isAdding}
      <form
        transition:openDown
        onsubmit={(event) => {
          event.preventDefault();
          addButton.querySelector("button").click();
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
        <span bind:this={addButton}><WorkButton class="primary" {message} onclick={add}>Add</WorkButton></span
        >
      </form>
    {:else}
      <button type="button" class="btn" onclick={() => (isAdding = true)}
        ><Icon name="plus" size={16} />Add a passkey</button
      >
    {/if}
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
