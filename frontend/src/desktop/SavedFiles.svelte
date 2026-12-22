<!-- The files that a desktop keeps, and the buttons to start clean and to delete it. -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { api } from "../lib/api.js";
  import { ask } from "../lib/bubble.svelte.js";
  import { deleteDesktop } from "../lib/desktops.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { isOff } from "../lib/power.js";
  import { refresh } from "../lib/refresh.js";
  import { dateAndTime } from "../lib/text.js";

  let { desktop } = $props();

  const HALF_A_DAY = 12 * 3600;
  const message = new Message();
  const disk = $derived(desktop.state.disk);
  const isStopped = $derived(isOff(desktop.state.status));

  const text = $derived.by(() => {
    if (!disk) return "No saved files";
    const saved = `Saved ${dateAndTime(disk.saved_at)}`;
    const until = (disk.mem_expires || 0) - HALF_A_DAY; // so you do not come just too late
    if (!desktop.keep_apps || until < Date.now() / 1000) return saved;
    if (disk.mem_size === desktop.size) return `${saved}, open apps until ${dateAndTime(until)}`;
    return `${saved}. Pick the same size to get your open apps back`;
  });

  async function startClean(button, busy) {
    const text = "All your apps and files on it are deleted.";
    if (!(await ask(button, "Start clean?", text, "Delete"))) return false;
    busy();
    await api("POST", `/api/desktops/${desktop.id}/reset`);
    refresh();
  }

  async function deleteAll(button, busy) {
    if (!isStopped) throw new Error("Stop it first");
    const text = "All apps and files on it are gone for good.";
    if (!(await ask(button, `Delete ${desktop.name}?`, text, "Delete"))) return false;
    busy();
    await deleteDesktop(desktop.id);
  }
</script>

<div class="card column">
  <div class="row"><Icon name="disk" /><FadingText class="grow dim" {text} /></div>
  <div class="row">
    <WorkButton class="grow" icon="undo" {message} disabled={!disk || !isStopped} onclick={startClean}
      >Start clean</WorkButton
    >
    <WorkButton class="grow danger" icon="x" {message} onclick={deleteAll}>Delete</WorkButton>
  </div>
  <MessageLine message={message.current} />
</div>
