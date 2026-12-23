<!-- Asks for the API key of playit.gg: how you make it, and the field for it. -->
<script>
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Path from "../components/Path.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { Message } from "../lib/message.svelte.js";
  import { saveApiKey } from "../lib/playit.svelte.js";

  let { onsaved = () => {} } = $props();

  const message = new Message();
  let key = $state("");

  async function save(_, busy) {
    if (!key.trim()) return false;
    message.clear();
    busy();
    await saveApiKey(key.trim());
    key = "";
    onsaved();
  }
</script>

<div class="setup">
  <Path
    steps={[
      ["Press Create API Key", "On playit.gg, one time"],
      ["Pick the scopes for agents", "To see and to delete them"],
      ["Copy the secret", "And paste it here"],
    ]}
  />
  <div class="row key">
    <a class="btn" href="https://playit.gg/account/details/api-keys" target="_blank" rel="noopener"
      ><Icon name="full" size={16} />Open playit.gg</a
    >
    <input
      class="field grow"
      type="password"
      autocomplete="off"
      placeholder="Secret"
      aria-label="The secret of the API key"
      bind:value={key}
    />
    <WorkButton class="primary" {message} disabled={!key.trim()} onclick={save}>Save</WorkButton>
  </div>
  <MessageLine message={message.current} />
</div>

<style>
  .setup {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .key {
    gap: 12px;
  }
  .key .field {
    min-width: 0;
  }
  @media (max-width: 760px) {
    .key {
      flex-wrap: wrap;
    }
    .key > a {
      flex: 1 0 100%;
    }
  }
</style>
