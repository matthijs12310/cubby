<script>
  import MessageLine from "../../components/MessageLine.svelte";
  import { kindOf } from "../../lib/minecraft.js";
  import { fileSize } from "../../lib/text.js";
  import { zipProblem } from "../../lib/upload-world.js";
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();

  const file = $derived(form.worldFile);

  function pickFile(file) {
    const problem = zipProblem(file);
    if (problem) form.showError("worldFile", problem);
    else wizard.pickWorldFile(file);
  }
</script>

<Title text="Which world?" />
<Option
  icon="plus"
  name="New world"
  isPicked={form.world === "new"}
  onclick={() => wizard.pick("world", "new")}
/>
{#if !kindOf(form).isAlone}
  <Option
    icon="folder"
    name="Import"
    about={file ? `${file.name} (${fileSize(file.size)})` : "A Java world you have, as a .zip"}
    isPicked={form.world === "import"}
    onfile={pickFile}
  />
{/if}
<MessageLine message={form.errorAt("worldFile")} />
