<!-- The address and password for a Remote Desktop app. -->
<script>
  import CopyButton from "../components/CopyButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import { api } from "../lib/api.js";
  import { copyText } from "../lib/copy.js";
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";

  let { desktop } = $props();

  const rdp = $derived(desktop.state.rdp);
  const user = $derived(desktop.system === "windows" ? "Administrator" : "cubby");

  const address = $derived(rdp ? rdp.join(":") : "");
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
</script>

<div
  class="card column"
  title={desktop.system === "windows" ? "An RDP login takes over the desktop from this page" : undefined}
>
  <h2><Icon name="link" />Remote Desktop</h2>
  {#if address}
    <div transition:openDown><CopyButton text={address} /></div>
  {:else}
    <p class="dim small" transition:openDown>Shown when it is on</p>
  {/if}
  <div class="row">
    <span class="grow dim">{user}</span>
    <button type="button" class="btn compact" onclick={copyPassword}>
      <Icon name="lock" size={16} /><span class="rolling"><span>Password</span><span>Copied</span></span>
    </button>
  </div>
  <MessageLine message={message.current} />
  {#if address}
    <a class="btn" href="/api/desktops/{desktop.id}/rdp-file" transition:openDown
      ><Icon name="save" size={16} />.rdp file</a
    >
  {/if}
</div>
