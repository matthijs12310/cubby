<script>
  import { systemOf } from "../../lib/desktops.svelte.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const DISTROS = [
    { id: "ubuntu", about: "The most used one" },
    { id: "debian", about: "Calm and stable" },
    { id: "fedora", about: "The newest programs" },
  ];

  /** Not every distro has all desktops. */
  function pick(id) {
    if (!systemOf(id)?.looks.some((look) => look.id === form.look)) form.look = "xfce";
    wizard.pick("system", id);
  }
</script>

<Title text="Which Linux?" />
{#each DISTROS as { id, about }}
  <Option
    icon="monitor"
    name={systemOf(id)?.name ?? id}
    {about}
    isPicked={form.system === id}
    onclick={() => pick(id)}
  />
{/each}
