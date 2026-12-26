<!-- Friends can start the server: with a link to a page, or by joining. -->
<script>
  import Group from "./Group.svelte";
  import CopyButton from "../../components/CopyButton.svelte";
  import Details from "../../components/Details.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Setting from "../../components/Setting.svelte";
  import Switch from "../../components/Switch.svelte";
  import { api } from "../../lib/api.js";
  import { ask } from "../../lib/bubble.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { fadeIn, openDown } from "../../lib/motion.svelte.js";
  import { changeServer } from "../../lib/servers.svelte.js";
  import { isBedrock, isTerraria } from "../../lib/minecraft.js";
  import FriendsPageLook from "./FriendsPageLook.svelte";
  import JoinToStart from "./JoinToStart.svelte";

  let { server } = $props();

  const page = $derived(server.wake_token ? `/join/${server.wake_token}` : "");
  /** To send: setup-site/api/open.js goes to the long address of this Cubby. */
  const name = /^(.+)--cubby\.[a-z-]+\.modal\.run$/.exec(location.hostname)?.[1];
  const link = $derived(
    page && (name ? `https://getcubby.vercel.app/${name}/${server.wake_token}` : location.origin + page),
  );
  const message = new Message();

  /** `action` is "on", "off" or "new". */
  async function change(action) {
    try {
      const { wake_token } = await api("POST", `/api/mc/servers/${server.id}/wake`, { action });
      changeServer(server.id, { wake_token });
    } catch (error) {
      message.error(error.message);
    }
  }

  async function makeNewLink(event) {
    if (await ask(event.currentTarget, "Make a new link?", "The old link stops working.", "New link"))
      change("new");
  }
</script>

<Group icon="play" title="Friends can start it">
  <Setting name="Friends link" title="A page with only a Start button">
    <Switch
      isOn={!!link}
      question={{ title: "Turn the friends link off?", text: "The old link stops working." }}
      onchange={(isOn) => change(isOn ? "on" : "off")}
    />
  </Setting>
  <MessageLine message={message.current} />
  {#if link}
    <div class="row link" transition:openDown>
      {#key link}<span class="grow" in:fadeIn
          ><CopyButton text={link} label={link.replace("https://", "")} what="Link" /></span
        >{/key}
      <a
        class="btn square"
        href={page}
        target="_blank"
        rel="noopener"
        title="Open"
        aria-label="Open the friends page"
      >
        <Icon name="full" size={16} />
      </a>
      <button type="button" class="btn square" title="New link" aria-label="New link" onclick={makeNewLink}>
        <Icon name="undo" size={16} />
      </button>
    </div>
    <div transition:openDown>
      <Details title="Look of the page"><FriendsPageLook {server} /></Details>
    </div>
  {/if}
  {#if !isTerraria(server) && !isBedrock(server)}<JoinToStart {server} />{/if}
</Group>

<style>
  .link {
    gap: 8px;
  }
  .link .grow {
    display: flex;
  }
  .link :global(.copy-button) {
    flex: 1;
    min-width: 0;
  }
  .link :global(.copy-button .rolling) {
    flex: 1;
    text-align: left;
  }
</style>
