<!-- The last step of a desktop: the name, and all choices. -->
<script>
  import { systemOf } from "../../lib/desktops.svelte.js";
  import Choices from "./Choices.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const system = $derived(systemOf(form.system));
  const nameIn = (list) => (id) => list?.find((one) => one.id === id);
  const extras = $derived(
    (system?.extras ?? [])
      .filter(({ id }) => form.extras.includes(id))
      .map(({ name }) => name)
      .join(", "),
  );
  const rows = $derived([
    ...(form.system === "devbox"
      ? [
          { step: "extras", icon: "star", label: "Extra", value: extras || "Nothing" },
          {
            step: "keepFiles",
            icon: "archive",
            label: "After a stop",
            value: form.keepFiles ? "Kept" : "Thrown away",
          },
        ]
      : []),
    ...(system?.looks.length
      ? [
          { step: "distro", icon: "monitor", label: "Linux", value: system?.name },
          { step: "look", icon: "paint", label: "Desktop", value: nameIn(system?.looks)(form.look)?.name },
        ]
      : []),
    { step: "desktopSize", icon: "size", label: "Size", value: nameIn(system?.sizes)(form.size)?.label },
  ]);
</script>

<Title text="Give it a name" />
<input
  class="field"
  type="text"
  name="name"
  maxlength="40"
  placeholder={form.automaticName}
  aria-label="Name"
  bind:value={form.name}
/>
<Choices {rows} />
