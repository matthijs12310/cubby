<!-- Only for Terraria. -->
<script>
  import { WORLD_MODES } from "../../lib/minecraft.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

<Title text="How hard?" />
{#each WORLD_MODES as { id, name, about, icon }}
  <Option
    {icon}
    {name}
    {about}
    isPicked={form.worldMode === id}
    onclick={() => wizard.pick("worldMode", id)}
  />
{/each}
