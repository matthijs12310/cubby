<!-- The files that Windows keeps, and the button to start clean. -->
<script>
  import FadingText from "../components/FadingText.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { api } from "../lib/api.js";
  import { ask } from "../lib/bubble.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { refresh } from "../lib/refresh.js";
  import { dateAndTime } from "../lib/text.js";
  import { windowsSettings } from "../lib/windows.svelte.js";

  let { windows } = $props();

  const HALF_A_DAY = 12 * 3600;
  const message = new Message();

  const text = $derived.by(() => {
    const { disk } = windows;
    if (!disk) return "No saved files";
    const saved = `Saved ${dateAndTime(disk.saved_at)}`;
    const until = (disk.mem_expires || 0) - HALF_A_DAY; // so you do not come just too late
    if (!windowsSettings.keepApps || until < Date.now() / 1000) return saved;
    if (disk.mem_size === data.windowsSize) return `${saved}, open apps until ${dateAndTime(until)}`;
    return `${saved}. Pick the same size to get your open apps back`;
  });

  async function startClean(button, busy) {
    const text = "All your apps and files on it are deleted.";
    if (!(await ask(button, "Start with a clean Windows?", text, "Delete"))) return false;
    busy();
    await api("POST", "/api/win/reset");
    refresh();
  }
</script>

<div class="card column">
  <div class="row"><Icon name="disk" /><FadingText class="grow dim" {text} /></div>
  <WorkButton
    class="danger"
    icon="undo"
    {message}
    disabled={!windows.disk || windows.status !== "stopped"}
    onclick={startClean}>Clean Windows</WorkButton
  >
  <MessageLine message={message.current} />
</div>
