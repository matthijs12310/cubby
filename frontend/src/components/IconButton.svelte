<!-- The icon of a server, with a pencil: press it for another one. -->
<script>
  import Icon from "./Icon.svelte";
  import ServerIcon from "./ServerIcon.svelte";

  let {
    server,
    /** A picture that is not sent yet (base64). */
    picture = "",
    class: className = "on",
    ...more
  } = $props();
</script>

<button type="button" class="tile {className}" title="Change the icon" aria-label="Pick an icon" {...more}>
  <ServerIcon {server} {picture} size={22} />
  <span class="pencil"><Icon name="pencil" size={11} /></span>
</button>

<style>
  .tile {
    position: relative;
  }
  .pencil {
    position: absolute;
    right: -5px;
    bottom: -5px;
    display: grid;
    place-items: center;
    width: 19px;
    height: 19px;
    color: var(--on-accent);
    background: var(--accent);
    border-radius: 50%;
    transition: transform 0.14s;
  }
  .tile:hover .pencil {
    transform: scale(1.15);
  }
</style>
