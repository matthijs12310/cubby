<!-- The settings of a server. They are saved by themselves (lib/settings.svelte.js). -->
<script>
  import AddressCard from "./AddressCard.svelte";
  import DeleteCard from "./DeleteCard.svelte";
  import FriendsCard from "./FriendsCard.svelte";
  import GameCard from "./GameCard.svelte";
  import GeneralCard from "./GeneralCard.svelte";
  import TerrariaCard from "./TerrariaCard.svelte";
  import { isTerraria } from "../../lib/minecraft.js";
  import SizeCard from "./SizeCard.svelte";

  let { server } = $props();
</script>

<div class="cols" data-tab-body>
  <div class="scol"><GeneralCard {server} /><SizeCard {server} /></div>
  <div class="scol">
    {#if isTerraria(server)}<TerrariaCard {server} />{:else}<GameCard {server} />{/if}
  </div>
  <div class="scol"><AddressCard {server} /><FriendsCard {server} /><DeleteCard {server} /></div>
</div>

<style>
  .cols {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(330px, 1fr));
    align-items: start;
    gap: 14px;
  }
  .scol {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  @media (max-width: 760px) {
    .cols {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
