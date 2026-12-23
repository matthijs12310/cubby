<!-- Delete the world, reset the server, or delete all of it. -->
<script>
  import Group from "./Group.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { api, wait } from "../../lib/api.js";
  import { ask } from "../../lib/bubble.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { kindOf } from "../../lib/minecraft.js";
  import { linkTo, open } from "../../lib/page.svelte.js";
  import { isOff } from "../../lib/power.js";
  import { deleteServer, forget, loadServers } from "../../lib/servers.svelte.js";
  import { dropUnsaved, saveSettings, serverMessage } from "../../lib/settings.svelte.js";

  let { server } = $props();

  const id = $derived(server.id);
  const isStopped = $derived(isOff(server.state.status));
  const message = new Message();

  // Grey when there is nothing to delete, like on a new server. A server that is on has something, and says "Stop first".
  let has = $state({ world: false, all: false });
  const nothing = (isThere) => (isThere ? undefined : "Nothing to delete yet");

  $effect(() => {
    if (isStopped) lookWhatIsThere(id);
    else has = { world: true, all: true };
  });
  async function lookWhatIsThere(id) {
    has = await api("GET", `/api/mc/servers/${id}/reset`).catch(() => ({ world: true, all: true }));
  }

  /** `what` is "world" or "all". */
  async function reset(what, title, text, yes, button, busy) {
    if (!isStopped) throw new Error("Stop the server first");
    const { id } = server;
    if (!(await ask(button, title, text, yes))) return false;
    busy();
    await saveSettings();
    await api("POST", `/api/mc/servers/${id}/reset`, { what });
    if (what === "all") forget(id);
    message.show(
      what === "all" ? "The next start is like the first one" : "The next start makes a new world",
    );
    loadServers();
    wait(1700).then(() => lookWhatIsThere(id)); // after the check mark
  }

  const deleteWorld = (button, busy) =>
    reset(
      "world",
      "Delete the world?",
      "It is gone for good. Backups stay. The next start makes a new world.",
      "Delete",
      button,
      busy,
    );

  function resetServer(button, busy) {
    const { adds } = kindOf(server);
    const things = ["World", adds, "players and files"].filter(Boolean).join(", ");
    const text = `${things} are gone for good. Settings, address and backups stay.`;
    return reset("all", `Reset ${server.name}?`, text, "Reset", button, busy);
  }

  async function askDelete(event) {
    const { adds } = kindOf(server);
    const text = `World, ${adds ? `${adds} ` : "settings "}and backups are gone for good.`;
    if (!(await ask(event.currentTarget, `Delete ${server.name}?`, text, "Delete"))) return;
    const deleted = server; // on another page there is no `server` here any more
    dropUnsaved();
    open(linkTo.home());
    deleteServer(deleted).catch((error) => serverMessage.error(error.message));
  }
</script>

<Group icon="x" title="Delete" onlyPhoneTitle>
  <div class="row">
    <WorkButton
      class="grow"
      icon="globe"
      {message}
      disabled={!has.world}
      title={nothing(has.world)}
      onclick={deleteWorld}>Delete world</WorkButton
    >
    <WorkButton
      class="grow"
      icon="undo"
      {message}
      disabled={!has.all}
      title={nothing(has.all)}
      onclick={resetServer}>Reset server</WorkButton
    >
  </div>
  <MessageLine message={message.current} />
  <button type="button" class="btn danger" onclick={askDelete}
    ><Icon name="x" size={16} />Delete server</button
  >
</Group>
