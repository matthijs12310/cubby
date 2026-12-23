<!-- Under "Join address": the name in the Minekube address. Minekube is asked if you can have it, so it is not saved while
     you type. -->
<script>
  import MessageLine from "../../components/MessageLine.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { Message } from "../../lib/message.svelte.js";
  import { cleanMinekubeName, MINEKUBE_ENDING, minekubeNameProblem } from "../../lib/minecraft.js";
  import { takeMinekubeName } from "../../lib/minekube.js";
  import { openSideways } from "../../lib/motion.svelte.js";
  import { changeServer, loadServers } from "../../lib/servers.svelte.js";
  import { saveSettings } from "../../lib/settings.svelte.js";

  let { server } = $props();

  const message = new Message();
  let typed = $state(null);
  let isSaving = $state(false);
  const isOther = $derived(typed !== null && cleanMinekubeName(typed) !== server.minekube_name);

  async function save(_, busy) {
    const name = cleanMinekubeName(typed);
    const problem = minekubeNameProblem(name);
    if (problem) {
      message.error(problem, { stays: true });
      return false;
    }
    typed = name;
    isSaving = true;
    busy();
    try {
      await saveSettings();
      const { server: saved } = await takeMinekubeName(server.id, name);
      changeServer(server.id, saved);
      typed = null;
      loadServers(); // does it need a restart now?
    } catch (error) {
      message.error(error.message, { stays: true });
      return false;
    } finally {
      isSaving = false;
    }
  }
</script>

<form class="row" autocomplete="off" onsubmit={(event) => event.preventDefault()}>
  <input
    class={["field grow", { wrong: message.current?.isError }]}
    type="text"
    maxlength="16"
    spellcheck="false"
    aria-label="Name in the address"
    readonly={isSaving}
    value={typed ?? server.minekube_name}
    oninput={(event) => {
      typed = event.currentTarget.value;
      message.clear();
    }}
  />
  <span class="mono dim">{MINEKUBE_ENDING}</span>
  {#if isOther || isSaving}
    <span transition:openSideways><WorkButton type="submit" {message} onclick={save}>Save</WorkButton></span>
  {/if}
</form>
<MessageLine message={message.current} />

<style>
  form {
    flex-wrap: wrap;
  }
  .field {
    min-width: 130px;
  }
</style>
