<!-- The settings of a server, one part at a time. They are saved by themselves (lib/settings.svelte.js). -->
<script>
  import AddressCard from "./AddressCard.svelte";
  import DeleteCard from "./DeleteCard.svelte";
  import FriendsCard from "./FriendsCard.svelte";
  import GameCard from "./GameCard.svelte";
  import GeneralCard from "./GeneralCard.svelte";
  import SizeCard from "./SizeCard.svelte";
  import TerrariaCard from "./TerrariaCard.svelte";
  import ListAndPage from "../../components/ListAndPage.svelte";
  import { isTerraria } from "../../lib/minecraft.js";
  import { linkTo, open, page } from "../../lib/page.svelte.js";
  import { SETTINGS_PARTS } from "./parts.js";

  let { server } = $props();

  const CARDS = {
    general: GeneralCard,
    size: SizeCard,
    address: AddressCard,
    friends: FriendsCard,
    delete: DeleteCard,
  };
</script>

<ListAndPage
  title="Settings"
  items={SETTINGS_PARTS}
  picked={page.part}
  onpick={(part) => open(linkTo.server(server.id, "settings", part), { replace: !part })}
>
  {#snippet children(part)}
    {@const Card = part === "game" ? (isTerraria(server) ? TerrariaCard : GameCard) : CARDS[part]}
    <Card {server} />
  {/snippet}
</ListAndPage>
