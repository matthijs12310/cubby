<!-- The icon of a server: a drawn one (web/icons.js), or its own picture. -->
<script>
  /** `picture`: one that is not sent yet (base64). */
  let { server, size = 18, picture = "" } = $props();
  const mark = $derived(server.icon?.split("own:")[1]);
  const address = $derived.by(() => {
    if (picture) return `data:image/png;base64,${picture}`;
    return mark ? `/api/mc/servers/${server.id}/pic/icon?v=${mark}` : "";
  });
</script>

{@html window.serverIcon(server.icon || "", size, address)}
