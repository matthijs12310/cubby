<!-- Start, or Stop and Restart. While it starts or stops: the cube, and a small button to end it now. -->
<script>
  import Icon from "../components/Icon.svelte";
  import PowerButton from "../components/PowerButton.svelte";
  import { askRestart, askStop } from "../lib/ask-power.js";
  import { ask } from "../lib/bubble.svelte.js";
  import { data } from "../lib/data.svelte.js";
  import { smoothSize } from "../lib/motion.svelte.js";
  import { serverPower } from "../lib/power.js";
  import { restartServer, startServer, stopServer } from "../lib/servers.svelte.js";

  let {
    server,
    /** A Message, for errors. */
    message,
    /** Start and Stop are only an icon. */
    isSmall = false,
    /** Also say what it does, next to the cube. */
    showLabel = false,
  } = $props();

  const live = $derived(server.state);
  const power = $derived(serverPower(live));
  const run = (work) => work.catch((error) => message.error(error.message));

  /** The small button next to the cube. While it starts it can still stop as usual. */
  const endNow = $derived.by(() => {
    if (["on", "off"].includes(power.power)) return null;
    const isTooEarlyOrLate = ["stopping", "preparing", "restarting"].includes(live.status);
    if (isTooEarlyOrLate) return { label: "Force stop", press: forceStop };
    return { label: "Stop", press: () => run(stopServer(server.id)) };
  });

  async function forceStop(event) {
    const button = event.currentTarget;
    if (await ask(button, "Force stop?", "The last minutes are not saved.", "Force stop", "Wait"))
      run(stopServer(server.id, { force: true }));
  }

  async function stop(button) {
    if (await askStop(server, button)) run(stopServer(server.id));
  }

  async function restart(event) {
    if (await askRestart(server, event.currentTarget)) run(restartServer(server.id));
  }

  let buttons = $state();
  smoothSize(
    () => buttons,
    "width",
    () => [power.power, endNow?.label, isSmall],
  );
</script>

<div
  class={["row actions", { on: power.power === "on" }]}
  data-part="act"
  bind:this={buttons}
  inert={!data.areServersReal}
>
  <PowerButton
    id={server.id}
    {...power}
    {isSmall}
    {showLabel}
    onstart={() => run(startServer(server.id))}
    onstop={stop}
  />
  {#if power.power === "on"}
    <button type="button" class="btn square" title="Restart" aria-label="Restart" onclick={restart}
      ><Icon name="restart" size={isSmall ? 20 : 17} /></button
    >
  {/if}
  {#if endNow}
    <button
      type="button"
      class="btn square danger"
      title={endNow.label}
      aria-label={endNow.label}
      onclick={endNow.press}><Icon name="x" size={16} /></button
    >
  {/if}
</div>
