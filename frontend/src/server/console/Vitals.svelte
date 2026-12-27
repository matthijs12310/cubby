<!-- Who plays, how busy the machine is, and what it costs. -->
<script>
  import Avatar from "../../components/Avatar.svelte";
  import FadingText from "../../components/FadingText.svelte";
  import Icon from "../../components/Icon.svelte";
  import MessageLine from "../../components/MessageLine.svelte";
  import RollingNumber from "../../components/RollingNumber.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { Message } from "../../lib/message.svelte.js";
  import { kindOf } from "../../lib/minecraft.js";
  import { fadeIn, openDown, placesIn, smoothSize } from "../../lib/motion.svelte.js";
  import { screen } from "../../lib/screen.svelte.js";
  import { addTime } from "../../lib/servers.svelte.js";
  import { priceText, timeBetween, timeSince } from "../../lib/text.js";
  import { versionOf } from "../../lib/versions.svelte.js";

  let { server } = $props();

  const live = $derived(server.state);
  const isOn = $derived(live.status === "running");
  const players = $derived(live.players || []);
  const maxPlayers = $derived(live.max_players || server.props?.["max-players"] || 20);

  /** `part` is from 0 to 1. */
  const figures = $derived.by(() => {
    const { cpu_used: cpu, mem_used: memory } = live;
    const cpuPart = cpu == null ? 0 : cpu / server.cpu;
    const inGB = (megabytes) => megabytes / 1024;
    return [
      {
        name: "CPU",
        icon: "cpu",
        part: cpuPart,
        text: cpu == null ? "-" : `${Math.min(100, Math.round(cpuPart * 100))}%`,
      },
      {
        name: "Memory",
        icon: "disk",
        part: memory == null ? 0 : memory / server.ram_mb,
        text: memory == null ? "-" : `${inGB(memory).toFixed(1)} of ${inGB(server.ram_mb)} GB`,
      },
    ];
  });

  const minutesLeft = $derived.by(() => {
    if (!isOn || !live.idle_min || players.length) return null;
    return Math.max(0, Math.ceil(live.idle_min - (live.now - live.last_player_at) / 60));
  });

  /** Until the longest run is over: then it also stops when people play. */
  const secondsLeft = $derived(isOn && live.deadline ? Math.max(0, live.deadline - live.now) : null);
  const canAddTime = $derived(live.latest - live.deadline > 60); // older servers don't have `latest`
  const message = new Message();
  let isAdding = $state(false);

  async function addHour() {
    message.clear();
    isAdding = true;
    try {
      await addTime(server.id);
    } catch (error) {
      message.error(error.message);
    }
    isAdding = false;
  }

  const facts = $derived(
    [
      { icon: "cube", name: kindOf(server).name, value: versionOf(server, data.latest) },
      isOn && live.ready_at && { icon: "clock", name: "On for", value: timeSince(live.ready_at) },
      minutesLeft !== null && { icon: "moon", name: "Empty, stops in", value: `${minutesLeft} min` },
    ].filter(Boolean),
  );

  // Who comes and goes.
  let names = $state();
  const places = placesIn(() => names);
  $effect.pre(() => {
    players;
    places.remember();
  });
  smoothSize(
    () => names,
    "height",
    () => players.length,
  );
</script>

<div class="vitals">
  {#if isOn || !screen.isPhone}
    <div class="card grow column players" transition:openDown>
      <div class="row"><Icon name="users" /><RollingNumber text="{players.length}/{maxPlayers}" /></div>
      {#if players.length}
        <div class="names" bind:this={names} transition:openDown>
          {#each players as name (name)}
            <div class="line" in:fadeIn out:places.leave animate:places.move>
              <Avatar {name} {server} /><span class="one-line">{name}</span>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {/if}
  {#if isOn}
    <div class="card column machine" transition:openDown>
      {#each figures as { name, icon, part, text } (name)}
        <div class="column">
          <div class="row"><Icon name={icon} /><span class="grow dim">{name}</span><FadingText {text} /></div>
          <div class="bar"><i style:transform="scaleX({Math.min(1, part)})"></i></div>
        </div>
      {/each}
    </div>
  {/if}
  <div class="card column facts">
    {#each facts as { icon, name, value } (icon)}
      <div class="line" transition:openDown>
        <Icon name={icon} /><span class="dim">{name}</span><span class="value">{value}</span>
      </div>
    {/each}
    {#if secondsLeft !== null}
      <div
        class="line"
        transition:openDown
        title={live.restarts && server.restart_at_end
          ? "Then it restarts, or stops when nobody plays"
          : "Then it stops, also when people play"}
      >
        <Icon name="power" /><span class="dim">Time left</span>
        <span class={["value", { soon: secondsLeft < 1800 }]}
          ><FadingText text={timeBetween(0, secondsLeft)} /></span
        >
        {#if canAddTime}
          <button type="button" class="btn hour" title="One hour more" disabled={isAdding} onclick={addHour}
            >+1 h</button
          >
        {/if}
      </div>
      <MessageLine message={message.current} />
    {/if}
    <div class="line">
      <span class="dim">Cost</span><span class="big value">{priceText(server.cost_hour)}</span>
    </div>
  </div>
</div>

<style>
  .facts {
    gap: 4px;
  }
  .facts .line {
    min-height: 30px;
  }
  .facts :global(.icon) {
    color: var(--dim);
  }
  .value {
    margin-left: auto;
  }
  .soon {
    color: var(--warn);
  }
  .hour {
    height: 28px;
    margin: 0 0 0 2px;
    padding: 0 9px;
    font-size: 13px;
  }
  .names {
    position: relative;
  }
  @media (max-width: 760px) {
    .players {
      flex: none !important; /* or it can not close */
      min-height: 0 !important;
    }
    .names {
      display: flex;
      flex-wrap: wrap;
      gap: 2px 18px;
    }
    .names .line {
      min-height: 36px;
    }
    .machine {
      flex-flow: row wrap; /* on a small phone they go under each other */
      gap: 12px 22px;
    }
    .machine > .column {
      flex: 1 0 168px;
    }
  }
</style>
