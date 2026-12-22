<!-- The credit of Modal that is left this month. Click it to say if a credit card is linked. -->
<script>
  import Icon from "../components/Icon.svelte";
  import Question from "../components/Question.svelte";
  import RollingNumber from "../components/RollingNumber.svelte";
  import { api } from "../lib/api.js";
  import { openBubble } from "../lib/bubble.svelte.js";
  import { screen } from "../lib/screen.svelte.js";
  import { dollars } from "../lib/text.js";

  let { isOpen } = $props();

  const EVERY_MS = 5 * 60 * 1000;
  /** Modal can't always tell it. Then there is nothing to show. */
  let isUnknown = $state(false);
  let credit = $state.raw(null);

  const load = async (...request) => {
    try {
      credit = await api(...request);
      isUnknown = false;
    } catch {
      isUnknown = !credit;
    }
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

{#if credit}
  <button
    type="button"
    class="card row"
    title="{dollars(credit.used)} of ${credit.credit} credit used this month"
    onclick={askForCard}
  >
    <Icon name="wallet" size={22} /><RollingNumber text={dollars(credit.left)} /><span class="dim">left</span>
  </button>
{:else if !isUnknown}
  <div class="card row"><Icon name="wallet" size={22} /></div>
{/if}
