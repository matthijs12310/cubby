<!-- One list of players, like the whitelist. -->
<script>
  import Avatar from "../../components/Avatar.svelte";
  import Icon from "../../components/Icon.svelte";
  import List from "../../components/List.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import { buttonOf, isPlayerBusy } from "../../lib/players.svelte.js";

  let {
    server,
    /** {id, icon, title, names, buttons}. buttons(name) gives {action, label, icon, text, class}. */
    card,
    message,
    canChange,
    /** (action, name, button, row) */
    onpress,
    /** Something at the end of the title. */
    extra = undefined,
  } = $props();

  const isBusy = (action, name) => isPlayerBusy(server.id, action, name);
  /** Where a message shows. */
  const rowOf = (name) => `${card.id}:${name}`;
</script>

{#snippet player(name)}
  <div class="line">
    <Avatar {name} /><span class="grow one-line">{name}</span>
    {#each card.buttons(name) as { action, label, icon, text, class: className } (buttonOf(action))}
      <button
        type="button"
        class={["btn compact", className, { square: !text, working: isBusy(action, name) }]}
        title={label}
        aria-label="{label} {name}"
        disabled={!canChange}
        onclick={(event) => onpress(action, name, event.currentTarget, rowOf(name))}
      >
        {#if isBusy(action, name)}<Spinner />{:else if icon}<Icon name={icon} size={16} />{/if}{text}
      </button>
    {/each}
  </div>
  <MessageLine message={message.for(rowOf(name))} />
{/snippet}

<div class="card column">
  <h2><Icon name={card.icon} /><span class="grow">{card.title}</span>{@render extra?.()}</h2>
  <MessageLine message={message.for(card.id)} />
  {#if card.names.length}
    <List items={card.names} keyOf={(name) => name} item={player} gap={10} />
  {:else}
    <p class="dim small">Nobody</p>
  {/if}
</div>
