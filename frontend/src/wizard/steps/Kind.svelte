<script>
  import { gameOf, KINDS } from "../../lib/minecraft.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
  const kinds = $derived(KINDS.filter((kind) => gameOf({ kind: kind.id }) === gameOf(form)));
</script>

<Title text="Which kind?" />
<div class="kinds-of-server">
  {#each kinds as { id, icon, name, about, experimental }}
    <Option
      {icon}
      {name}
      {about}
      {experimental}
      isPicked={form.kind === id}
      onclick={() => wizard.pick("kind", id)}
    />
  {/each}
</div>

<style>
  .kinds-of-server {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
  @media (max-width: 560px) {
    .kinds-of-server {
      grid-template-columns: minmax(0, 1fr);
      gap: 7px;
    }
  }
</style>
