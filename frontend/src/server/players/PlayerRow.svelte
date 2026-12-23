<!-- One player: a picture, the name, and a button for everything you can do with them. A green button is on. -->
<script>
  import Avatar from "../../components/Avatar.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Spinner from "../../components/Spinner.svelte";
  import { fadeIn, openSideways, swapIn } from "../../lib/motion.svelte.js";
  import { buttonOf, isPlayerBusy } from "../../lib/players.svelte.js";

  let {
    server,
    /** {name, isOnline, isBanned} */
    player,
    /** A list of {action, label, icon, text, class}. */
    buttons,
    /** {text, isError}, shows under the row. */
    message,
    canChange,
    /** (action, name, button) */
    onpress,
  } = $props();

  const { name, isOnline, isBanned } = $derived(player);
  const isBusy = (action) => isPlayerBusy(server.id, action, name);
</script>

<div class={["line", { banned: isBanned }]}>
  <Avatar {name} {server} />
  <span class="grow who">
    <span class="one-line" title={name}>{name}</span>
    {#if isOnline}<i class="dot on" title="Online"></i>{/if}
    {#if isBanned}<small in:fadeIn>Banned</small>{/if}
  </span>
  {#each buttons as { action, label, icon, text, class: className } (buttonOf(action))}
    <button
      type="button"
      class={["btn compact", className, { square: !text, working: isBusy(action) }]}
      title={label}
      aria-label="{label} {name}"
      disabled={!canChange}
      transition:openSideways
      onclick={(event) => onpress(action, name, event.currentTarget)}
    >
      {#if isBusy(action) || icon}
        <span class="button-icon" transition:openSideways>
          {#key isBusy(action) || icon}
            <span in:swapIn
              >{#if isBusy(action)}<Spinner />{:else}<Icon name={icon} size={16} />{/if}</span
            >
          {/key}
        </span>
      {/if}{text}
    </button>
  {/each}
</div>
<MessageLine {message} />

<style>
  .line {
    min-height: 46px;
  }
  .who {
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
    margin: 0;
  }
  .banned .who {
    color: var(--dim);
  }
  small {
    color: var(--stop);
    font-size: 13px;
  }
  @media (max-width: 760px) {
    .line {
      gap: 7px;
    }
  }
</style>
