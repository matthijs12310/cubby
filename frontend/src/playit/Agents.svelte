<!-- The agents in your playit.gg account that Cubby does not use. They take places. Only an API key may delete them. -->
<script>
  import Icon from "../components/Icon.svelte";
  import List from "../components/List.svelte";
  import MessageLine from "../components/MessageLine.svelte";
  import Notice from "../components/Notice.svelte";
  import Path from "../components/Path.svelte";
  import WorkButton from "../components/WorkButton.svelte";
  import { ask } from "../lib/bubble.svelte.js";
  import { Message } from "../lib/message.svelte.js";
  import { openDown } from "../lib/motion.svelte.js";
  import { deleteAgent, forgetApiKey, playit, saveApiKey } from "../lib/playit.svelte.js";

  const message = new Message();
  const { has_key: hasKey, others, problem } = $derived(playit.agents);

  let isOpen = $state(false);
  let key = $state("");
  const isAsking = $derived(!hasKey && (isOpen || playit.agentLeft));

  async function save(_, busy) {
    if (!key.trim()) return false;
    message.clear();
    busy();
    await saveApiKey(key.trim());
    key = "";
    isOpen = false;
  }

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
    <div class="setup" transition:openDown>
      <Path
        steps={[
          ["Press Create API Key", "On playit.gg, one time"],
          ["Pick the scopes for agents", "To see and to delete them"],
          ["Copy the secret", "And paste it here"],
        ]}
      />
      <div class="row key">
        <a class="btn" href="https://playit.gg/account/details/api-keys" target="_blank" rel="noopener"
          ><Icon name="full" size={16} />Open playit.gg</a
        >
        <input
          class="field grow"
          type="password"
          autocomplete="off"
          placeholder="Secret"
          aria-label="The secret of the API key"
          bind:value={key}
        />
        <WorkButton class="primary" {message} disabled={!key.trim()} onclick={save}>Save</WorkButton>
      </div>
    </div>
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
  .setup {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .key .field {
    min-width: 0;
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
    .key {
      flex-wrap: wrap;
    }
    .key > a {
      flex: 1 0 100%;
    }
  }
</style>
