<!-- The first step: what do you want to make? -->
<script>
  import Icon from "../../components/Icon.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { systemOf } from "../../lib/desktops.svelte.js";
  import { costPerHour, sizesOf } from "../../lib/minecraft.js";
  import { dollars } from "../../lib/text.js";
  import { wizard } from "../wizard.svelte.js";

  const from = (price) => (price == null ? "" : `from ${dollars(price)}/h`);
  const game = (kind) => from(costPerHour(sizesOf({ kind })[0], "flex", data.pricing)?.low);
  const cheapest = (system) => systemOf(system)?.sizes[0].cost_hour.low;

  const services = $derived([
    {
      icon: "cube",
      name: "Minecraft",
      about: game("paper"),
      press: () => wizard.makeServer("paper"),
    },
    {
      icon: "tree",
      name: "Terraria",
      about: game("terraria"),
      press: () => wizard.makeServer("terraria"),
    },
    {
      icon: "monitor",
      name: "Windows RDP",
      about: from(cheapest("windows")),
      press: () => wizard.makeDesktop("windows"),
    },
    {
      icon: "linux",
      name: "Linux RDP",
      about: from(cheapest("ubuntu")),
      press: () => wizard.makeDesktop("ubuntu"),
    },
    {
      icon: "code",
      name: "Devbox",
      about: from(cheapest("devbox")),
      press: () => wizard.makeDesktop("devbox"),
    },
  ]);
</script>

<div class="services">
  {#each services as { icon, name, about, press }}
    <button type="button" class="service" disabled={!press} onclick={press}>
      <Icon name={icon} size={48} />
      <span><b>{name}</b><br /><span class="small">{about}</span></span>
    </button>
  {/each}
</div>

<style>
  .services {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }
  .service {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 14px;
    height: 184px;
    margin: 0;
    color: var(--dim);
    text-align: center;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
    transition:
      border-color 0.15s,
      background-color 0.15s,
      transform 0.14s;
  }
  .service:hover:not(:disabled) {
    border-color: var(--dim);
  }
  .service:hover:not(:disabled) :global(.icon) {
    color: var(--accent);
  }
  .service:active:not(:disabled) {
    transform: scale(0.98);
  }
  .service:disabled {
    opacity: 0.45;
    cursor: default;
  }
  b {
    color: var(--ink);
    font-size: 17px;
  }

  @media (max-width: 560px) {
    .services {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .service {
      gap: 12px;
      height: 150px;
      margin: 0;
    }
    b {
      font-size: 15px;
    }
  }
</style>
