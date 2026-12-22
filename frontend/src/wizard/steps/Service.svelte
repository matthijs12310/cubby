<!-- The first step: what do you want to make? -->
<script>
  import Icon from "../../components/Icon.svelte";
  import { data } from "../../lib/data.svelte.js";
  import { costPerHour, SIZES } from "../../lib/minecraft.js";
  import { linkTo, open } from "../../lib/page.svelte.js";
  import { dollars } from "../../lib/text.js";
  import { wizard } from "../wizard.svelte.js";

  const from = (price) => (price == null ? "" : `from ${dollars(price)}/h`);
  const windowsPrices = $derived(Object.values(data.windows?.sizes || {}).map((size) => size.cost_hour.low));

  const services = $derived([
    {
      icon: "cube",
      name: "Minecraft",
      about: from(costPerHour(SIZES[0], "flex", data.pricing)?.low),
      press: () => wizard.next(),
    },
    {
      icon: "monitor",
      name: "Windows",
      about: from(windowsPrices.length ? Math.min(...windowsPrices) : null),
      press: openWindows,
    },
    { icon: "code", name: "Devbox", about: "Later" },
  ]);

  function openWindows() {
    wizard.close();
    open(linkTo.windows());
  }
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
    height: 300px;
    margin-top: 10px;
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
    .service {
      gap: 12px;
      height: 290px;
      margin: 5px 0;
    }
    b {
      font-size: 15px;
    }
  }
</style>
