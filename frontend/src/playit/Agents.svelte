<!-- The agents in your playit.gg account that Cubby does not use. They take places. Only an API key may delete them. -->
<script>
  import Icon from "../components/Icon.svelte";
  import List from "../components/List.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";
  import { deleteAgent, forgetApiKey, playit } from "../lib/playit.svelte.js";
  import ApiKey from "./ApiKey.svelte";

  const message = new Message();
  const { has_key: hasKey, others, problem } = $derived(playit.agents);

  let isOpen = $state(false);
  const isAsking = $derived(!hasKey && (isOpen || playit.agentLeft));

  async function forget(button) {
    const text = "Then Cubby can't delete agents any more.";
    if (await ask(button, "Forget the API key?", text, "Forget"))
      forgetApiKey().catch((error) => message.error(error.message));
  }

  async function remove(agent, button, busy) {
    const text = agent.online
      ? "It is on now, so a program uses it. Its addresses are deleted too."
      : "Its addresses are deleted too.";
    if (!(await ask(button, `Delete ${agent.name}?`, text, "Delete"))) return false;
    busy();
    await deleteAgent(agent);
  }

  function close() {
    isOpen = playit.agentLeft = false;
    message.clear();
  }
</script>

<section class="agents">
  <div class="row">
    <span class="dim"><Icon name="plug" size={20} /></span>
    <span class="grow words">
      <b>{playit.agentLeft && !hasKey ? "The agent is still on playit.gg" : "Other agents"}</b>
      <span class="dim">
        {#if !hasKey}{playit.agentLeft
            ? "Cubby can delete it with an API key"
            : "Cubby can delete them with an API key"}
        {:else if others.length}They take places in your playit.gg account
        {:else if !problem}None{/if}
      </span>
    </span>
    {#if hasKey}
      <button type="button" class="btn compact" onclick={(event) => forget(event.currentTarget)}
        >Forget key</button
      >
    {:else if isAsking}
      <button type="button" class="btn compact square" title="Close" aria-label="Close" onclick={close}
        ><Icon name="x" size={16} /></button
      >
    {:else}
      <button type="button" class="btn compact" onclick={() => (isOpen = true)}>Add key</button>
    {/if}
  </div>

  {#if isAsking}
    <div transition:openDown><ApiKey onsaved={() => (isOpen = false)} /></div>
  {/if}
  <MessageLine message={message.current} />
  {#if hasKey && problem}<Notice title="The agents could not be loaded" text={problem} />{/if}

  {#if hasKey && others.length}
    <List items={others} gap={8}>
      {#snippet item(agent)}
        <div class="row agent">
          <i class={["dot", { on: agent.online }]}></i>
          <span class="grow one-line" title={agent.name}>{agent.name}</span>
          <span class="dim small">{agent.online ? "On" : "Off"}</span>
          <WorkButton
            icon="x"
            class="compact square"
            {message}
            onclick={(button, busy) => remove(agent, button, busy)}
            title="Delete this agent"
            aria-label="Delete {agent.name}"
          />
        </div>
      {/snippet}
    </List>
  {/if}
</section>

<style>
  .agents {
    display: flex;
    flex-direction: column;
    gap: 14px;
    padding: 14px 20px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 18px;
  }
  .row {
    gap: 12px;
  }
  .words {
    display: grid;
    gap: 2px;
    font-size: 14px;
  }
  .agent {
    min-height: 50px;
    padding: 0 8px 0 14px;
    background: var(--side);
    border: 1px solid var(--line);
    border-radius: 12px;
  }
  @media (max-width: 760px) {
    .agents {
      padding: 14px;
    }
  }
</style>
