<!-- All players in one list: who plays, the whitelist, operators and banned players. Above it who wants to join. -->
<script>
  import Choices from "../../components/Choices.svelte";
  import Icon from "../../components/Icon.svelte";
  import List from "../../components/List.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import Notice from "../../components/Notice.svelte";
  import Switch from "../../components/Switch.svelte";
  import WorkButton from "../../components/WorkButton.svelte";
  import { ask } from "../../lib/bubble.svelte.js";
  import { isBedrock, isTerraria } from "../../lib/minecraft.js";
  import { data } from "../../lib/data.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { openDown } from "../../lib/motion.svelte.js";
  import { changePlayer, isWhitelistOn, setWhitelist } from "../../lib/players.svelte.js";
  import { isRunning } from "../../lib/servers.svelte.js";
  import PlayerRow from "./PlayerRow.svelte";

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

  // ---- one list with everybody. The buttons above it show a part of it.

  const people = $derived.by(() => {
    const found = {};
    const add = (names, mark) => {
      for (const name of names ?? []) (found[name.toLowerCase()] ??= { name })[mark] = true;
    };
    add(answer?.online, "isOnline"); // first, so its name is written in the right way
    add(answer?.whitelist, "isWhitelisted");
    add(answer?.ops, "isOperator");
    add(answer?.banned, "isBanned");
    return Object.values(found).sort(
      (a, b) =>
        !!b.isOnline - !!a.isOnline || !!a.isBanned - !!b.isBanned || a.name.localeCompare(b.name, "en"),
    );
  });

  const filters = $derived(
    [
      { id: "all", name: "All", has: () => true },
      { id: "online", name: "Online", has: ({ isOnline }) => isOnline },
      !terraria && { id: "whitelist", name: "Whitelist", has: ({ isWhitelisted }) => isWhitelisted },
      !terraria && { id: "ops", name: "Operators", has: ({ isOperator }) => isOperator },
      !bedrock && !isTShock && { id: "banned", name: "Banned", has: ({ isBanned }) => isBanned },
    ]
      .filter(Boolean)
      .map((filter) => ({ ...filter, count: people.filter(filter.has).length })),
  );
  let picked = $state("all");
  const filter = $derived(filters.find(({ id }) => id === picked) ?? filters[0]);
  const shown = $derived(people.filter(filter.has));

  function buttonsOf({ isOnline, isWhitelisted, isOperator, isBanned }) {
    if (isBanned) return [{ action: "unban", label: "Unban", icon: "undo" }];
    return [
      !terraria && {
        action: isWhitelisted ? "whitelist-remove" : "whitelist-add",
        label: isWhitelisted ? "Take off the whitelist:" : "Put on the whitelist:",
        icon: "lock",
        class: isWhitelisted && "is-on",
      },
      !terraria && {
        action: isOperator ? "deop" : "op",
        label: isOperator ? "Take operator away from" : "Make operator:",
        icon: "star",
        class: isOperator && "is-on",
      },
      isOnline && { action: "kick", label: "Kick", icon: "out" },
      !bedrock && !isTShock && { action: "ban", label: "Ban", icon: "ban", class: "danger" },
    ].filter(Boolean);
  }

  const asked = $derived((answer?.asked ?? []).map((name) => ({ name })));
  const ASKED_BUTTONS = [
    { action: "allow", label: "Allow", text: "Allow", class: "primary" },
    { action: "refuse", label: "Hide", icon: "x" },
  ];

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
</script>

{#snippet row(player)}
  <PlayerRow
    {server}
    {player}
    buttons={buttonsOf(player)}
    message={message.for(player.name)}
    {canChange}
    onpress={(action, name, button) => changeInRow(action, name, button, name)}
  />
{/snippet}
{#snippet askedRow(player)}
  <PlayerRow
    {server}
    {player}
    buttons={ASKED_BUTTONS}
    message={message.for(`ask:${player.name}`)}
    {canChange}
    onpress={(action, name, button) => changeInRow(action, name, button, `ask:${name}`)}
  />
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
  <div class="under">
    {#if problem && !answer}
      <Notice kind="bad" title="The players could not be loaded" text={problem} />
    {:else if answer && !canChange}
      <Notice kind="info" icon="play" title="Start the server to change players" />
    {/if}
  </div>

  {#if asked.length}
    <div class="under" transition:openDown>
      <div class="card column asked">
        <h2><Icon name="users" />Wants to join</h2>
        <List items={asked} keyOf={({ name }) => name} item={askedRow} />
      </div>
    </div>
  {/if}
  {#if answer}
    <div class="card column people">
      <div class="top">
        {#if filters.length > 2}
          <Choices
            class="filters"
            label="Show"
            options={filters}
            picked={filter.id}
            onpick={({ id }) => (picked = id)}
          >
            {#snippet option({ name, count })}<b>{name}</b>{#if count}<span class="dim">{count}</span
                >{/if}{/snippet}
          </Choices>
        {:else}
          <h2><Icon name="users" />Online</h2>
        {/if}
        {#if !terraria}
          <label class="row only" title="Only players on the whitelist can join">
            <Icon name="lock" />Whitelist
            <Switch label="Whitelist" isOn={isWhitelistOn(server.id)} onchange={switchWhitelist} />
          </label>
        {/if}
      </div>
      <MessageLine message={message.for("whitelist")} />
      <List
        items={shown}
        keyOf={({ name }) => name.toLowerCase()}
        item={row}
        empty={picked === "online" ? "Nobody is playing" : "Nobody"}
      />
    </div>
  {/if}
</div>

<style>
  .under:not(:empty) {
    margin-bottom: 14px;
  }
  .asked {
    border-color: var(--accent);
  }
  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px 20px;
  }
  .top :global(.filters) {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .top :global(.filters .choice) {
    width: auto;
    min-height: 38px;
    padding: 6px 12px;
    gap: 7px;
    font-size: 14px;
  }
  .only {
    gap: 9px;
    min-height: 38px;
    cursor: pointer;
  }
  .only > :global(.icon) {
    color: var(--dim);
  }
  /* More than one next to each other, so a name is close to its buttons */
  .people :global(.list) {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(340px, 100%), 1fr));
    column-gap: 34px !important; /* the list sets its own gap */
  }
  @media (max-width: 760px) {
    .top :global(.filters) {
      flex-wrap: nowrap;
      gap: 5px;
      width: 100%;
    }
    .top :global(.filters .choice) {
      flex: 1 1 auto;
      justify-content: center;
      padding: 6px 4px;
      font-size: 13px;
    }
    .top :global(.filters .dim) {
      display: none;
    }
    .only {
      width: 100%;
    }
  }
</style>
