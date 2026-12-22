<!-- All files of Cubby. -->
<script>
  import { linkTo, page } from "../lib/page.svelte.js";
  import FileBrowser from "./FileBrowser.svelte";
</script>

<FileBrowser folder={page.folder} linkTo={linkTo.files} hasHelp />
