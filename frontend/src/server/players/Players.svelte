<!-- Who plays, who wants to join, the whitelist, operators and banned players. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Switch from "../../components/Switch.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { ask } from "../../lib/bubble.svelte.js";
  import { isBedrock, isTerraria } from "../../lib/minecraft.js";
  import { data } from "../../lib/data.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { growIn, openDown, placesIn } from "../../lib/motion.svelte.js";
  import { changePlayer, isWhitelistOn, setWhitelist } from "../../lib/players.svelte.js";
  import { isRunning } from "../../lib/servers.svelte.js";
  import PlayerCard from "./PlayerCard.svelte";

  let { server, problem } = $props();

  /** Terraria has no whitelist and no operators. TShock has its own commands for bans. */
  const terraria = $derived(isTerraria(server));
  /** Bedrock has no bans. */
  const bedrock = $derived(isBedrock(server));
  const isTShock = $derived(server.kind === "tshock");

  const answer = $derived(data.players[server.id]);
  /** Only a running server can change its lists. */
  const canChange = $derived(!!answer?.live && isRunning(server));
  const message = new Message();
  let typedName = $state("");

  const operator = (name) =>
    answer.ops.includes(name)
      ? { action: "deop", label: "Take operator away from", icon: "star", class: "is-on" }
      : { action: "op", label: "Make operator:", icon: "star" };
  const BAN = { action: "ban", label: "Ban", icon: "ban", class: "danger" };

  const cards = $derived.by(() => {
    if (!answer) return [];
    const { asked = [], online, whitelist, ops, banned } = answer;
    const KICK = { action: "kick", label: "Kick", icon: "out" };
    const bannedCard = {
      id: "banned",
      icon: "ban",
      title: "Banned",
      names: banned,
      buttons: () => [{ action: "unban", label: "Unban", icon: "undo" }],
    };
    if (terraria) {
      const buttons = () => (isTShock ? [KICK] : [KICK, BAN]);
      const onlineCard = { id: "online", icon: "users", title: "Online", names: online, buttons };
      return isTShock ? [onlineCard] : [onlineCard, bannedCard];
    }
    const bans = bedrock ? [] : [BAN];
    return [
      asked.length && {
        id: "ask", // refused by the whitelist
        icon: "users",
        title: "Wants to join",
        names: asked,
        buttons: () => [
          { action: "allow", label: "Allow", text: "Allow", class: "primary" },
          { action: "refuse", label: "Hide", icon: "x" },
        ],
      },
      {
        id: "online",
        icon: "users",
        title: "Online",
        names: online,
        buttons: (name) => [operator(name), KICK, ...bans],
      },
      {
        id: "whitelist",
        icon: "lock",
        title: "Whitelist",
        names: whitelist,
        buttons: (name) => [
          operator(name),
          ...bans,
          { action: "whitelist-remove", label: "Remove", icon: "x" },
        ],
      },
      {
        id: "ops",
        icon: "star",
        title: "Operators",
        names: ops,
        buttons: (name) => [operator(name), ...bans],
      },
      !bedrock && bannedCard,
    ].filter(Boolean);
  });

  /** `at` is the row where a message shows, or "" for the field. */
  async function change(action, name, button, { at = "", busy = () => {} } = {}) {
    // An Xbox name can have spaces.
    const right = bedrock ? /^[^"\\,]{1,20}$/ : /^[A-Za-z0-9_.]{1,20}$/;
    if (!terraria && !right.test(name)) {
      message.error("Type a player name", { at, stays: true });
      return false;
    }
    if (action === "ban") {
      const text = "They can't join until you unban them.";
      if (!(await ask(button, `Ban ${name}?`, text, "Ban", "Cancel"))) return false;
    }
    busy();
    const text = await changePlayer(server.id, action, name);
    if (text) message.show(text, { at }); // the rest you see in the lists
  }

  const changeTyped = (action) => async (button, busy) => {
    const name = typedName.trim();
    const isDone = await change(action, name, button, { busy });
    if (isDone !== false && typedName.trim() === name) typedName = "";
    return isDone;
  };

  const changeInRow = (action, name, button, at) =>
    change(action, name, button, { at }).catch((error) => message.error(error.message, { at }));

  const switchWhitelist = (isOn) =>
    setWhitelist(server.id, isOn).catch((error) => message.error(error.message, { at: "whitelist" }));

  // "Wants to join" comes and goes: the other cards move to their new place.
  let list = $state();
  const places = placesIn(() => list);
  $effect.pre(() => {
    cards.length;
    places.remember();
  });
</script>

{#snippet whitelistSwitch()}
  <Switch label="Whitelist" isOn={isWhitelistOn(server.id)} onchange={switchWhitelist} />
{/snippet}

<div data-tab-body>
  {#if !terraria}
    <form class="row add-player" autocomplete="off" onsubmit={(event) => event.preventDefault()}>
      <input
        type="text"
        class={["field grow", { wrong: message.for("")?.isError }]}
        maxlength="20"
        placeholder="Player name"
        aria-label="Player name"
        spellcheck="false"
        disabled={!canChange}
        bind:value={typedName}
        oninput={() => message.clear()}
      />
      <WorkButton
        type="submit"
        icon="plus"
        {message}
        disabled={!canChange}
        onclick={changeTyped("whitelist-add")}>Whitelist</WorkButton
      >
      <WorkButton icon="star" {message} disabled={!canChange} onclick={changeTyped("op")}>Operator</WorkButton
      >
      {#if !bedrock}
        <WorkButton class="danger" icon="ban" {message} disabled={!canChange} onclick={changeTyped("ban")}
          >Ban</WorkButton
        >
      {/if}
    </form>
  {/if}
  <div class="under"><MessageLine message={message.for("")} /></div>
  {#if answer && !canChange}
    <p class="dim row under" transition:openDown>
      <Icon name="play" size={16} />Start the server to change players
    </p>
  {/if}

  {#if problem && !answer}
    <p class="note">{problem}</p>
  {/if}
  <div class="lists" bind:this={list}>
    {#each cards as card (card.id)}
      <div in:growIn out:places.leave animate:places.move>
        <PlayerCard
          {server}
          {card}
          {message}
          {canChange}
          onpress={changeInRow}
          extra={card.id === "whitelist" ? whitelistSwitch : undefined}
        />
      </div>
    {/each}
  </div>
</div>

<style>
  .under:not(:empty) {
    margin-bottom: 14px;
  }
  .lists {
    position: relative;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    align-items: start;
    gap: 14px;
  }
</style>
