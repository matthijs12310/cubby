<!-- How big the machine is. -->
<script>
  import Group from "./Group.svelte";
  import Choices from "../../components/Choices.svelte";
  import Details from "../../components/Details.svelte";
  import Icon from "../../components/Icon.svelte";
  import Select from "../../components/Select.svelte";
  import Setting from "../../components/Setting.svelte";
  import Switch from "../../components/Switch.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { costPerHour, sizesOf } from "../../lib/minecraft.js";
  import { changeSettings } from "../../lib/settings.svelte.js";
  import { dollars } from "../../lib/text.js";

  let { server } = $props();

  const MEMORY = [1, 2, 3, 4, 6, 8, 12, 16, 20, 24, 28, 32].map((gb) => [gb * 1024, `${gb} GB`]);
  const PARTS = { 0.25: "A quarter", 0.5: "Half" };
  const CPU_MIN = [0.25, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 8].map((cpu) => [cpu, PARTS[cpu] ?? `${cpu}`]);
  const CPU_MAX = [1, 2, 4, 6, 8, 10, 12, 14, 16].map((cpu) => [cpu, `${cpu}`]);

  const picked = $derived(
    sizesOf(server).find(
      ({ ram_mb, cpu, cpu_min }) =>
        ram_mb === server.ram_mb && cpu === server.cpu && cpu_min === server.cpu_min,
    ),
  );
  const sizes = $derived(
    sizesOf(server).map((size) => {
      const cost = costPerHour(size, server.mode, data.pricing);
      return {
        ...size,
        title: `${size.ram_mb / 1024} GB memory`,
        price: cost ? `${dollars(cost.low)}/h` : "",
      };
    }),
  );
  // svelte-ignore state_referenced_locally
  let isExactOpen = $state(!picked);

  const change = (size) => changeSettings(server, size);

  function pick({ id, ram_mb, cpu, cpu_min }) {
    change({ ram_mb, cpu, cpu_min });
    if (id === "huge") isExactOpen = true; // there you choose how big
  }

  // What is always yours can not be more than what it can use at most: the other one goes along.
  const changeCpuMin = (cpu_min) => change({ cpu_min, cpu: Math.max(cpu_min, server.cpu) });
  const changeCpu = (cpu) => change({ cpu, cpu_min: Math.min(cpu, server.cpu_min) });
</script>

<Group icon="size" title="Size">
  <div class="sizes">
    <Choices class="choices-row" label="Size" options={sizes} picked={picked?.id} onpick={pick}>
      {#snippet option({ name, players, price })}
        <b>{name}</b><span class="row"><Icon name="users" size={15} />up to {players}</span><span class="dim"
          >{price}</span
        >
      {/snippet}
    </Choices>
  </div>
  <Setting icon="shield" name="Never interrupted, 3x price" title="Off: Modal can move it, rarely">
    <Switch isOn={server.mode === "steady"} onchange={(isOn) => change({ mode: isOn ? "steady" : "flex" })} />
  </Setting>
  <Details title="Exact size" bind:isOpen={isExactOpen}>
    <Setting icon="disk" name="Memory">
      <Select
        value={server.ram_mb}
        options={MEMORY}
        onpick={(memory) => change({ ram_mb: Number(memory) })}
      />
    </Setting>
    <Setting icon="cpu" name="CPU, always yours" title="You always pay this">
      <Select value={server.cpu_min} options={CPU_MIN} onpick={(cpu) => changeCpuMin(Number(cpu))} />
    </Setting>
    <Setting icon="cpu" name="CPU, at most" title="Paid only while in use">
      <Select value={server.cpu} options={CPU_MAX} onpick={(cpu) => changeCpu(Number(cpu))} />
    </Setting>
  </Details>
</Group>

<style>
  .sizes {
    container-type: inline-size;
  }
  .sizes :global(.choices-row) {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
  @container (max-width: 350px) {
    .sizes :global(.choices-row) {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
  .sizes :global(.choice) {
    padding: 10px 8px;
  }
  .sizes .row {
    gap: 4px;
    white-space: nowrap;
  }
</style>
