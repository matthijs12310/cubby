<!-- The icon of a server: a drawn one (web/icons.js), or its own picture. -->
<script>
  let { server, size = 18 } = $props();
  const picture = $derived(server.icon?.split("own:")[1]);
  const address = $derived(picture ? `/api/mc/servers/${server.id}/pic/icon?v=${picture}` : "");
</script>

{@html window.serverIcon(server.icon || "", size, address)}
