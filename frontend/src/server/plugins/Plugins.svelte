<!-- What is installed, and next to it a search for more. Fabric and NeoForge have mods in place of plugins. -->
<script>
  import { onMount } from "svelte";
  import { Message } from "../../lib/message.svelte.js";
  import Finder from "./Finder.svelte";
  import Installed from "./Installed.svelte";
  import { finder, findPlugins, installPlugin, loadServerFiles } from "./plugins.svelte.js";

  let { server } = $props();

  const installedMessage = new Message();
  const finderMessage = new Message();

  onMount(() => {
    const { id } = server;
    loadServerFiles(id).catch((error) => installedMessage.error(error.message));
    if (finder.serverId !== id) findPlugins(id);
  });

  /** `message` is of the list where the button is. */
  async function install(plugin, message) {
    try {
      await installPlugin(server.id, plugin);
      if (server.state.status !== "stopped")
        installedMessage.show("Works from the next start", { at: plugin.id });
    } catch (error) {
      message.error(error.message, { at: plugin.id });
    }
  }
</script>

<div class="two-columns" data-tab-body>
  <Installed {server} message={installedMessage} oninstall={(plugin) => install(plugin, installedMessage)} />
  <Finder {server} message={finderMessage} oninstall={(plugin) => install(plugin, finderMessage)} />
</div>
