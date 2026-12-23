<!-- The bubble at a button (lib/bubble.svelte.js). A press next to it, Escape or the wheel closes it. -->
<script>
  import { bubble } from "../lib/bubble.svelte.js";
  import { bubbleAway } from "../lib/motion.svelte.js";

  const { now } = $derived(bubble);

  let box = $state();
  let place = $state({ left: 0, top: 0, tip: 0, isUnder: false });

  $effect(() => {
    if (!now || !box) return;
    const { at } = now;
    const follow = new ResizeObserver(() => (place = placeAt(at, box))); // what is in it can grow
    follow.observe(box);
    place = placeAt(at, box);
    const first = box.querySelector("input") ?? box.querySelector("button, a");
    first?.focus({ preventScroll: true });
    if (first?.matches("input")) first.select();
    return () => follow.disconnect();
  });

  /** Above the button, or under it when there is no room. */
  function placeAt(at, box) {
    const middleOfScreen = { left: innerWidth / 2, top: innerHeight / 2, bottom: innerHeight / 2, width: 0 };
    const target = at.isConnected ? at.getBoundingClientRect() : middleOfScreen;
    const width = box.offsetWidth;
    const height = box.offsetHeight;
    const middle = target.left + target.width / 2;
    const left = Math.max(10, Math.min(innerWidth - width - 10, middle - width / 2));
    const isUnder = target.top - height - 14 <= 8;
    return {
      left,
      top: isUnder ? target.bottom + 13 : target.top - height - 13,
      tip: Math.max(18, Math.min(width - 18, middle - left)),
      isUnder,
    };
  }

  function pressed(event) {
    if (!now || box?.contains(event.target)) return;
    event.stopPropagation(); // this press only closes the bubble, not the window behind it
    now.close();
  }

  function keyPressed(event) {
    if (!now || event.key !== "Escape") return;
    event.stopPropagation();
    now.close();
  }
</script>

<svelte:window
  onmousedowncapture={pressed}
  onkeydowncapture={keyPressed}
  onwheelcapture={pressed}
  onhashchange={() => now?.close()}
/>

{#if now}
  {#key now}
    <div
      class={["bubble", { under: place.isUnder }]}
      role="alertdialog"
      style="left:{place.left}px;top:{place.top}px;--tip:{place.tip}px"
      bind:this={box}
      out:bubbleAway|global
    >
      <now.Content {...now.properties} close={now.close} />
    </div>
  {/key}
{/if}
