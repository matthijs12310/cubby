<!-- Only for Terraria. -->
<script>
  import { WORLD_SIZES } from "../../lib/minecraft.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

<Title text="How big is the world?" />
{#each WORLD_SIZES as { id, name, about }}
  <Option
    icon="globe"
    {name}
    {about}
    isPicked={form.worldSize === id}
    onclick={() => wizard.pick("worldSize", id)}
  />
{/each}
