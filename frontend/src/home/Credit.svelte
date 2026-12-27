<!-- The money: the credit of Modal that is left this month, and what it costs now. The bar is what is left. Click it to
     say if a credit card is linked. -->
<script>
  import Icon from "../components/Icon.svelte";
  import Question from "../components/Question.svelte";
  import RollingNumber from "../components/RollingNumber.svelte";
  import { api } from "../lib/api.js";
  import { openBubble } from "../lib/bubble.svelte.js";
  import { openSideways } from "../lib/motion.svelte.js";
  import { screen } from "../lib/screen.svelte.js";
  import { dollars } from "../lib/text.js";

  let { isOpen, costNow } = $props();

  const EVERY_MS = 5 * 60 * 1000;
  /** Modal can't always tell it. Then only the cost shows. */
  let credit = $state.raw(null);

  const load = async (...request) => {
    credit = await api(...request).catch(() => credit);
  };
  $effect(() => {
    if (!isOpen || !screen.isVisible) return;
    load("GET", "/api/credits");
    const timer = setInterval(() => load("GET", "/api/credits"), EVERY_MS);
    return () => clearInterval(timer);
  });

  async function askForCard(event) {
    const hasCard = await openBubble(event.currentTarget, Question, {
      title: "Is a credit card linked to Modal?",
      text: "With a card you get $30 of credit every month, without one $1.",
      yes: "Yes",
      no: "No",
      isSafe: true,
    });
    if (hasCard !== undefined) await load("POST", "/api/credits", { has_card: hasCard });
  }
</script>

<button
  type="button"
  class="money"
  disabled={!credit}
  title={credit ? `${dollars(credit.used)} of $${credit.credit} credit used this month` : "Cost now"}
  onclick={askForCard}
>
  <Icon name="wallet" size={24} />
  {#if credit}
    <span class="part left" transition:openSideways>
      <RollingNumber text={dollars(credit.left)} /><span class="dim">left</span>
    </span>
  {/if}
  <span class="part now"><RollingNumber text={costNow} /><span class="dim">now</span></span>
  {#if credit}
    <span class="bar"
      ><i style:transform="scaleX({Math.min(1, credit.left / (credit.credit || 1))})"></i></span
    >
  {/if}
</button>

<style>
  .money {
    position: relative;
    display: flex;
    align-items: center;
    gap: 18px;
    /* Safari can keep the place too narrow after the font comes in. */
    min-width: max-content;
    height: 60px;
    padding: 0 16px 0 14px;
    overflow: hidden;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 11px;
    transition: border-color 0.15s;
  }
  .money:hover:not(:disabled) {
    border-color: var(--dim);
  }
  .money:disabled {
    cursor: default;
  }
  .money > :global(.icon) {
    color: var(--dim);
  }
  .part {
    display: flex;
    align-items: baseline;
    gap: 6px;
    white-space: nowrap;
  }
  .part > :global(:first-child) {
    flex: none; /* so the words never go over the number */
    font-size: 23px;
  }
  .part .dim {
    overflow: hidden;
    font-size: 14.5px;
  }
  .bar {
    position: absolute;
    inset: auto 0 0;
    height: 4px;
    border-radius: 0;
  }
  @media (max-width: 760px) {
    .money {
      width: 100%;
      min-width: 0;
    }
    .now {
      margin-left: auto;
    }
  }
</style>
