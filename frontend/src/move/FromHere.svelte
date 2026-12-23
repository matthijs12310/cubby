<!-- This is the old Cubby: it makes the code. -->
<script>
  import CopyButton from "../components/CopyButton.svelte";
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Pane from "../components/Pane.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { costOfMove, makeCode, move, stopSending } from "../lib/move.svelte.js";
  import { dollars, fileSize } from "../lib/text.js";

  const STEPS = ["start", "code", "copying", "done"];
  const message = new Message();
  const step = $derived(move.sending.step);

  function make(_, busy) {
    message.clear();
    busy();
    return makeCode();
  }

  async function stop(button, busy) {
    message.clear();
    if (step === "copying" && !(await ask(button, "Stop the move?", "Your servers stay here.", "Stop")))
      return false;
    busy();
    await stopSending();
  }

  async function useAgain(button, busy) {
    message.clear();
    const text = "Changes in your new Cubby do not come back. Never start the same server on both.";
    if (!(await ask(button, "Use the servers here again?", text, "Use them", "No"))) return false;
    busy();
    await stopSending();
  }
</script>

<Pane position={STEPS.indexOf(step)} watch={move.code} role="status">
  <div class="stage">
    {#if step === "start"}
      <Icon name="send" size={34} />
      <b class="big">To another account</b>
      <span class="dim">Your servers go along, with their worlds and addresses</span>
      <span class="cost"
        ><Icon name="wallet" size={18} />{#if move.size === null}
          Costs about {dollars(costOfMove(1e10))} for 10 GB. Keep that left here.
        {:else}
          Costs about {dollars(costOfMove(move.size))} for your {fileSize(move.size)}. Keep that left here.
        {/if}</span
      >
      <WorkButton class="primary" icon="link" {message} onclick={make}>Make a code</WorkButton>
    {:else if step === "code"}
      <b class="big">Paste this in your new Cubby</b>
      <span class="dim">On its page Move. It works one time, for 30 minutes.</span>
      {#if move.code}
        <CopyButton text={move.code} label="Copy the code" what="Code" class="primary" />
      {:else}
        <WorkButton icon="undo" {message} onclick={make}>New code</WorkButton>
      {/if}
      <WorkButton class="compact" {message} onclick={stop}>Cancel</WorkButton>
    {:else if step === "copying"}
      <cube-load></cube-load>
      <b>Your new Cubby gets everything</b>
      <span class="dim">Your servers can't start until it is done</span>
      <WorkButton class="compact" {message} onclick={stop}>Stop</WorkButton>
    {:else}
      <Icon name="check" size={34} />
      <b class="big">Everything moved</b>
      <span class="dim">Is all good there? Then you can delete this Cubby on modal.com.</span>
      <a class="btn primary" href={move.sending.to}><Icon name="full" size={16} />Open the new one</a>
      <WorkButton class="compact" {message} onclick={useAgain}>Use this one again</WorkButton>
    {/if}
  </div>
</Pane>
<MessageLine message={message.current} />
