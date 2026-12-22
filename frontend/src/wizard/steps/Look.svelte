<script>
  import { systemOf } from "../../lib/desktops.svelte.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const ABOUT = {
    xfce: { icon: "bolt", about: "Light and quick" },
    kde: { icon: "paint", about: "Looks like Windows, with many settings" },
    cinnamon: { icon: "paint", about: "Looks like Windows" },
    mate: { icon: "folder", about: "Simple, with a menu at the top" },
  };
</script>

<Title text="Which desktop?" />
{#each systemOf(form.system)?.looks ?? [] as { id, name }}
  <Option
    icon={ABOUT[id]?.icon ?? "monitor"}
    {name}
    about={ABOUT[id]?.about}
    isPicked={form.look === id}
    onclick={() => wizard.pick("look", id)}
  />
{/each}
