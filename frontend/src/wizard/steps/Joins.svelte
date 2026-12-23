<!-- Can players with another version of Minecraft join? -->
<script>
  import RiskyVersions from "../../components/RiskyVersions.svelte";
  import { versionsOf } from "../../lib/versions.svelte.js";
  import { JOINS } from "../joins.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
  const own = $derived(form.version === "latest" ? versionsOf(form.kind)?.latest : form.version);
</script>

<Title text="Which Minecraft can join?" />
{#each JOINS as { id, name, about, icon }}
  <Option
    {icon}
    name={id === "own" && own ? `Only ${own}` : name}
    {about}
    isPicked={form.joins === id}
    onclick={() => wizard.pick("joins", id)}
  />
{/each}
{#if form.riskyVersions}
  <RiskyVersions
    versions={form.riskyVersions}
    isAllowed={form.risky}
    onchange={(isAllowed) => {
      form.risky = isAllowed;
      form.save();
    }}
  />
{/if}
