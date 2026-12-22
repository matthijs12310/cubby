<script>
  import { systemOf } from "../../lib/desktops.svelte.js";
  import { priceText } from "../../lib/text.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

<Title text="How big?" />
{#each systemOf(form.system)?.sizes ?? [] as { id, label, cost_hour }}
  <Option
    icon="monitor"
    name={label}
    right={priceText(cost_hour)}
    isPicked={form.size === id}
    onclick={() => wizard.pick("size", id)}
  />
{/each}
