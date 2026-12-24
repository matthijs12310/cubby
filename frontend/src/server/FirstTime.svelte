<!-- The first time that a server is on: one wave of light from its address, and under it what to do with it. -->
<script module>
  /** The server that shows it now. */
  const now = $state({ id: "" });
  let timer;

  export const isFirstTime = (server) => !!server.first_time || now.id === server.id;
</script>

<script>
  import { onMount } from "svelte";
  import Icon from "../components/Icon.svelte";
  import { fadeAway, popIn } from "../lib/motion.svelte.js";
  import { changeSettings } from "../lib/settings.svelte.js";

  let { server, isAbove = false } = $props();

  const LONG_ENOUGH_MS = 20_000;
  let place = $state();
  let wave = $state.raw(null);

  const close = () => {
    clearTimeout(timer);
    now.id = "";
  };

  onMount(() => {
    if (!server.first_time) return; // it was here already, on another tab
    now.id = server.id;
    changeSettings(server, { first_time: false });
    clearTimeout(timer);
    timer = setTimeout(close, LONG_ENOUGH_MS);
    const { left, top, width, height } = place.parentElement.getBoundingClientRect();
    wave = { x: left + width / 2, y: top + height / 2 };
  });

  // You copied the address.
  $effect(() => {
    const { parentElement } = place;
    parentElement.addEventListener("click", close);
    return () => parentElement.removeEventListener("click", close);
  });
</script>

<div class={["place", { above: isAbove }]} bind:this={place}>
  <div class="tip" in:popIn|global={{ delay: 250 }} out:fadeAway role="status">
    <Icon name="check" size={16} />It is on. Send this to your friends
  </div>
</div>
{#if wave}
  <i class="wave" style:left="{wave.x}px" style:top="{wave.y}px" onanimationend={() => (wave = null)}></i>
{/if}

<style>
  .place {
    position: absolute;
    top: calc(100% + 10px);
    left: 0;
    z-index: 5;
  }
  .above {
    top: auto;
    bottom: calc(100% + 6px);
    left: 54px; /* above the address, next to Home */
  }
  .tip {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 10px 14px;
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;
    background: var(--side);
    border: 1px solid var(--accent);
    border-radius: 12px;
    box-shadow: 0 8px 24px var(--shade);
  }
  .tip > :global(.icon) {
    color: var(--accent);
  }
  .wave {
    position: fixed;
    width: 1500px;
    height: 1500px;
    margin: -750px 0 0 -750px;
    border-radius: 50%;
    background: radial-gradient(
      circle,
      transparent 45%,
      color-mix(in srgb, var(--accent) 16%, transparent) 64%,
      transparent 70%
    );
    pointer-events: none;
    animation: wave 1.5s cubic-bezier(0.2, 0.6, 0.4, 1) both;
  }
  @keyframes wave {
    from {
      transform: scale(0);
    }
    to {
      transform: none;
      opacity: 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .wave {
      display: none;
    }
  }
</style>
