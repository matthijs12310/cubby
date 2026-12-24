<!-- playit.gg, Minekube or Modal, next to each other. -->
<script>
  import Icon from "../../components/Icon.svelte";
  import { ADDRESSES, canAddBedrock, gameOf, kindOf } from "../../lib/minecraft.js";
  import { wizard } from "../wizard.svelte.js";
  import Title from "./Title.svelte";

  let { form } = $props();

  const picked = $derived(form.address || "playit");
  /** Can friends on a phone or console join too? In Terraria everybody plays the same game. */
  function withBedrock(address) {
    if (form.isTerraria) return address;
    const canJoin = { playit: canAddBedrock(form), minekube: true, modal: false }[address.id];
    return canJoin
      ? { ...address, good: [...address.good, "Bedrock can join"] }
      : { ...address, bad: [...address.bad, "No Bedrock"] };
  }

  /** On the kinds with plugins the time left takes the place of the ad, see servers/Countdown.java. */
  const hasAd = $derived(kindOf(form).adds !== "plugins");
  const withAd = (address) =>
    address.id === "minekube" && hasAd
      ? { ...address, bad: ["Ad in the player list", ...address.bad] }
      : address;

  const addresses = $derived(
    ADDRESSES.filter(({ id }) => id !== "minekube" || !form.isTerraria).map((address) => {
      const problem = address.id === "minekube" && form.minekubeProblem;
      return problem ? { ...address, isOff: true, good: [], bad: [problem] } : withBedrock(withAd(address));
    }),
  );
</script>

<Title text="How do friends join?" about="They type an address like this in {gameOf(form)}" />
<div class={["addresses", { two: addresses.length === 2 }]}>
  {#each addresses as { id, name, title, example, good, bad, isOff }}
    <button
      type="button"
      disabled={isOff}
      aria-pressed={picked === id}
      onclick={() => wizard.pick("address", id)}
    >
      <b class="name">{title}</b>
      <span class="example"><b>{example[0]}</b>{example[1]}</span>
      {#each good as text}<span class="row good"><Icon name="check" size={16} />{text}</span>{/each}
      {#each bad as text}<span class="row bad-side"><Icon name="x" size={16} />{text}</span>{/each}
      <span class="by">{name}</span>
    </button>
  {/each}
</div>

<style>
  .addresses {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }
  .two {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  button {
    display: flex;
    flex-direction: column;
    gap: 9px;
    padding: 14px 12px;
    font-size: 14px;
    text-align: left;
    background: var(--field);
    border: 1px solid var(--line);
    border-radius: 14px;
    transition:
      border-color 0.15s,
      background-color 0.15s,
      transform 0.14s;
  }
  button:hover {
    border-color: var(--dim);
  }
  button:active {
    transform: scale(0.98);
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .name {
    min-height: 40px;
    font-size: 16px;
    line-height: 1.25;
  }
  /* Looks like the address field in Minecraft */
  .example {
    display: block;
    padding: 9px 10px;
    color: var(--dim);
    font: 12px/1.4 var(--mono);
    overflow-wrap: anywhere;
    background: var(--address-bar);
    border: 1px solid var(--address-line);
    border-radius: 7px;
  }
  .example b {
    display: block;
    color: var(--ink);
    font-size: 14px;
    font-weight: 500;
  }
  .row {
    gap: 7px;
    align-items: flex-start;
  }
  .good :global(.icon) {
    color: var(--accent);
  }
  .bad-side {
    color: var(--dim);
  }
  .bad-side :global(.icon) {
    color: var(--stop);
  }
  .by {
    margin-top: auto;
    padding-top: 9px;
    color: var(--dim);
    font-size: 13px;
    border-top: 1px solid var(--line);
  }

  @media (max-width: 560px) {
    .addresses,
    .two {
      grid-template-columns: minmax(0, 1fr);
    }
    button {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px 10px;
    }
    .name,
    .example {
      grid-column: 1 / -1;
      min-height: 0;
    }
    .example b {
      display: inline;
    }
    .by {
      display: none;
    }
  }
</style>
