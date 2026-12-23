<!-- This is the new Cubby: it uses the code, shows what there is, and gets it. -->
<script>
  import Icon from "../components/Icon.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Pane from "../components/Pane.svelte";
  import RollingNumber from "../components/RollingNumber.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { costOfMove, look, move, startMove, stopMove } from "../lib/move.svelte.js";
  import { linkTo, open } from "../lib/page.svelte.js";
  import { dollars, fileSize } from "../lib/text.js";

  const STEPS = ["start", "ready", "copying", "error", "done"];
  const message = new Message();
  const { step, what, at, problem } = $derived(move.receiving);
  const part = $derived(at?.total ? at.done / at.total : 0);
  const count = $derived(what?.servers.length ?? 0);
  let code = $state("");

  async function use(_, busy) {
    message.clear();
    busy();
    await look(code);
    code = "";
  }
  async function start(_, busy) {
    message.clear();
    busy();
    await startMove();
  }
  async function cancel(button, busy) {
    message.clear();
    const text = "What is here already is deleted. The old Cubby keeps everything.";
    if (step !== "ready" && !(await ask(button, "Stop the move?", text, "Stop"))) return false;
    busy();
    await stopMove();
  }
  async function finish() {
    open(linkTo.home());
    await stopMove().catch(() => {}); // only clears this page
  }
</script>

<Pane position={STEPS.indexOf(step)} role="status">
  <div class="stage">
    {#if step === "start"}
      <Icon name="save" size={34} />
      <b class="big">To this Cubby</b>
      <span class="dim">Make a code in your old Cubby, on its page Move</span>
      <form class="row" onsubmit={(event) => event.preventDefault()}>
        <input
          class="field grow"
          placeholder="Paste the code"
          aria-label="Code"
          autocomplete="off"
          spellcheck="false"
          bind:value={code}
        />
        <WorkButton type="submit" class="primary" {message} disabled={!code.trim()} onclick={use}
          >Next</WorkButton
        >
      </form>
    {:else if step === "ready"}
      <b class="big">{count} {count === 1 ? "server" : "servers"}, {fileSize(what.size)}</b>
      <ul class="servers">
        {#each what.servers as { id, name, icon, size } (id)}
          <li>
            {@html window.serverIcon(icon.startsWith("own:") ? "" : icon, 20)}
            <span class="one-line grow">{name}</span><span class="dim">{fileSize(size)}</span>
          </li>
        {/each}
      </ul>
      <span class="cost"><Icon name="wallet" size={18} />Costs about {dollars(costOfMove(what.size))}</span>
      {#if what.desktops}<span class="dim small">Desktops and devboxes can't go along</span>{/if}
      <div class="row">
        <WorkButton {message} onclick={cancel}>Cancel</WorkButton>
        <WorkButton class="primary" icon="save" {message} onclick={start}>Move here</WorkButton>
      </div>
    {:else if step === "copying"}
      <cube-load></cube-load>
      <b class="big"><RollingNumber text="{Math.floor(part * 100)}%" /></b>
      <div class="bar"><i style:transform="scaleX({part})"></i></div>
      <span class="dim">You can close this page</span>
      <WorkButton class="compact" {message} onclick={cancel}>Stop</WorkButton>
    {:else if step === "error"}
      <span class="bad"><Icon name="alert" size={34} /></span>
      <b class="big">It stopped half way</b>
      <span class="dim">{problem}</span>
      <div class="row">
        <WorkButton {message} onclick={cancel}>Cancel</WorkButton>
        <WorkButton class="primary" icon="undo" {message} onclick={start}>Go on</WorkButton>
      </div>
    {:else}
      <Icon name="check" size={34} />
      <b class="big">Everything is here</b>
      <span class="dim">Send your friends their new link. The join addresses stay the same.</span>
      <button type="button" class="btn primary" onclick={finish}>To my servers</button>
    {/if}
  </div>
</Pane>
<MessageLine message={message.current} />

<style>
  form {
    width: min(420px, 100%);
  }
  .field {
    min-width: 0;
  }
  .servers {
    display: grid;
    gap: 2px;
    width: min(420px, 100%);
    max-height: 264px;
    margin: 0;
    padding: 0;
    overflow: auto;
    list-style: none;
  }
  li {
    display: flex;
    align-items: center;
    gap: 11px;
    height: 42px;
    padding: 0 12px;
    text-align: left;
    background: var(--field);
    border-radius: 9px;
  }
  .bar {
    width: min(420px, 100%);
  }
  .bad {
    color: var(--stop);
  }
</style>
