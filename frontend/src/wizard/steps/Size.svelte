<script>
  import { data } from "../../lib/data.svelte.js";
  import { costPerHour, sizesOf } from "../../lib/minecraft.js";
  import { dollars } from "../../lib/text.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  function price(size) {
    const cost = costPerHour(size, form.mode, data.pricing);
    if (!cost) return "";
    return `${size.id === "huge" ? "from " : ""}${dollars(cost.low)}/h`;
  }
</script>

<Title text="How many players?" />
{#each sizesOf(form) as size}
  <Option
    icon={size.id === "huge" ? "gear" : "users"}
    name={size.name}
    about="Up to {size.players} players*{size.id === 'huge' ? ', more memory' : ''}"
    right={price(size)}
    isPicked={form.size === size.id}
    onclick={() => wizard.pick("size", size.id)}
  />
{/each}
<p class="dim small">
  * An estimate. It can be more or less, that depends on what players do and on your plugins.
</p>
