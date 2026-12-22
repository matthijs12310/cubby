<!-- A switch. With `question` it asks before it goes off, and stays on until you say yes. -->
<script>
  import { ask } from "../lib/bubble.svelte.js";

  let {
    isOn,
    /** Gets true or false. The switch waits for it, so give a promise when it takes a moment. */
    onchange,
    /** {title, text}, or null */
    question = null,
    label = undefined,
    disabled = false,
  } = $props();

  let isBusy = false;

  async function changed(event) {
    const input = event.currentTarget;
    const wanted = input.checked;
    if (!question) return onchange(wanted);
    input.checked = isOn;
    if (isBusy) return;
    isBusy = true;
    if (wanted || (await ask(input, question.title, question.text, "Turn off"))) {
      input.checked = wanted;
      await onchange(wanted);
      input.checked = isOn;
    }
    isBusy = false;
  }
</script>

<input type="checkbox" class="switch" aria-label={label} checked={isOn} {disabled} onchange={changed} />
