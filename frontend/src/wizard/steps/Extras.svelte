<!-- What a devbox gets next to what is always there. You can pick more than one. -->
<script>
  import { systemOf } from "../../lib/desktops.svelte.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

<Title text="What else do you want on it?" />
<p class="dim">Python, Node, Docker and Git are always there.</p>
{#each systemOf(form.system)?.extras ?? [] as { id, name, about }}
  <Option
    icon={id === "vscode" ? "code" : "star"}
    {name}
    {about}
    isPicked={form.extras.includes(id)}
    onclick={() => wizard.pickExtra(id)}
  />
{/each}
