<!-- All ways into a devbox: VS Code in the browser, SSH, and VS Code on this computer. -->
<script>
  import CopyButton from "../components/CopyButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { api } from "../lib/api.js";
  import { copyText } from "../lib/copy.js";
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";

  let { desktop } = $props();

  const now = $derived(desktop.state);
  const isOn = $derived(now.status === "running");
  const ssh = $derived(isOn && now.ssh ? { host: now.ssh[0], port: now.ssh[1] } : null);
  const message = new Message();

  async function copyPassword(event) {
    const button = event.currentTarget;
    try {
      const { password } = await api("GET", `/api/desktops/${desktop.id}/creds`);
      if (password) copyText(password, button, "Password");
      else message.show("Made at the first start");
    } catch (error) {
      message.error(error.message);
    }
  }

  let isKeyOpen = $state(false);
  let keys = $state("");
  async function openKeys() {
    if (isKeyOpen) return (isKeyOpen = false);
    try {
      keys = (await api("GET", "/api/ssh-keys")).keys;
      isKeyOpen = true;
    } catch (error) {
      message.error(error.message);
    }
  }
  async function saveKeys(button, busy) {
    busy();
    keys = (await api("PUT", "/api/ssh-keys", { keys })).keys;
    isKeyOpen = false;
    message.show(isOn ? "Saved, for the next start" : "Saved");
  }
</script>

<div class="card column">
  <h2><Icon name="link" />SSH</h2>
  {#if ssh}
    <div transition:openDown><CopyButton text="ssh -p {ssh.port} cubby@{ssh.host}" what="Command" /></div>
  {:else}
    <p class="dim small" transition:openDown>Shown when it is on</p>
  {/if}
  <div class="row">
    <button type="button" class="btn grow" onclick={copyPassword}>
      <Icon name="lock" size={16} /><span class="rolling"><span>Password</span><span>Copied</span></span>
    </button>
    <button type="button" class="btn grow" aria-expanded={isKeyOpen} onclick={openKeys}>
      <Icon name="plug" size={16} />My key
    </button>
  </div>
  {#if isKeyOpen}
    <div class="column" transition:openDown>
      <textarea
        class="field mono"
        rows="4"
        spellcheck="false"
        placeholder="ssh-ed25519 AAAA..."
        aria-label="Your public SSH keys, one on each line"
        bind:value={keys}
      ></textarea>
      <WorkButton class="primary" icon="save" {message} onclick={saveKeys}>Save for all devboxes</WorkButton>
    </div>
  {/if}
  {#if ssh}
    <div class="row" transition:openDown>
      {#if now.web?.code}
        <a class="btn grow" href="/desktops/{desktop.id}/code" target="_blank" rel="noopener noreferrer"
          ><Icon name="code" size={16} />VS Code</a
        >
      {/if}
      <a
        class="btn grow"
        href="vscode://vscode-remote/ssh-remote+cubby@{ssh.host}:{ssh.port}/home/cubby"
        title="Opens VS Code on this computer. It needs the Remote SSH extension."
        ><Icon name="monitor" size={16} />On my PC</a
      >
    </div>
  {/if}
  <MessageLine message={message.current} />
</div>

<style>
  textarea {
    width: 100%;
    height: auto;
    padding: 10px 12px;
    font-size: 12.5px;
    resize: vertical;
  }
</style>
