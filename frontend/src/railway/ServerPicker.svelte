<!-- In the bubble: which server does the new address start? -->
<script>
  import ServerIcon from "../components/ServerIcon.svelte";

  let { servers, close } = $props();
</script>

<b>Which server does it start?</b>
<div class="column servers">
  {#each servers as server (server.id)}
    <button type="button" class="choice" onclick={() => close(server.id)}
      ><ServerIcon {server} />{server.name}</button
    >
  {/each}
</div>

<style>
  .servers {
    gap: 8px;
    max-height: min(320px, 50vh);
    margin-top: 12px;
    overflow: auto;
  }
</style>
