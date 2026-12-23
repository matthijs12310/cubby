<script>
  import { wizard } from "../wizard.svelte.js";
  import Option from "./Option.svelte";
  import Title from "./Title.svelte";

  let { form } = $props();
</script>

<Title text="What happens when it stops?" />
<Option
  icon="archive"
  name="Keep everything"
  about="Your files, and all that you installed"
  isPicked={form.keepFiles}
  onclick={() => wizard.pick("keepFiles", true)}
/>
<Option
  icon="undo"
  name="Throw it away"
  about="Empty again at every start"
  isPicked={!form.keepFiles}
  onclick={() => wizard.pick("keepFiles", false)}
/>
