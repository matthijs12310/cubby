<!-- Under "Join address": the name in the Minekube address. -->
<script>
  import MessageLine from "../../components/MessageLine.svelte";
  import TextField from "../../components/TextField.svelte";
  import { Message } from "../../lib/message.svelte.js";
  import { cleanMinekubeName, MINEKUBE_ENDING, minekubeNameProblem } from "../../lib/minecraft.js";
  import { changeSettings } from "../../lib/settings.svelte.js";

  let { server } = $props();

  const message = new Message();

  function rename(typed) {
    const name = cleanMinekubeName(typed);
    const problem = minekubeNameProblem(name);
    if (problem) return message.error(problem, { stays: true });
    message.clear();
    if (name !== server.minekube_name) changeSettings(server, { minekube_name: name }, { waitMs: 1000 });
  }
</script>

<label class="row" onfocusout={() => message.clear()}>
  <TextField
    class={["field grow", { wrong: message.current?.isError }]}
    value={server.minekube_name}
    maxlength="16"
    spellcheck="false"
    aria-label="Name in the address"
    onchange={rename}
  />
  <span class="mono dim">{MINEKUBE_ENDING}</span>
</label>
<MessageLine message={message.current} />
