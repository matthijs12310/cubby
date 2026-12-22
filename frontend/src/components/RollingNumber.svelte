<!-- A text where every digit rolls to its new value, like "$0.05/h". -->
<script module>
  const pen = document.createElement("canvas").getContext("2d");

  /** Digits are not equally wide: a 1 is narrower than an 8. Measured in the font of `element`. */
  function digitWidth(digit, element) {
    const style = getComputedStyle(element);
    pen.font = `${style.fontWeight} 100px ${style.fontFamily}`;
    return pen.measureText(digit).width / 100;
  }
</script>

<script>
  import { onMount } from "svelte";

  let { text } = $props();
  const characters = $derived([...String(text)]);
  // With more or fewer digits it is drawn again, and rolls from 0.
  const shape = $derived(String(text).replace(/\d/g, "0"));

  let fontsReady = $state(0);
  onMount(() => document.fonts?.ready.then(() => (fontsReady += 1)));

  /** The column 0 to 9 moves up to `digit`. The browser must see the start first, or it does not roll. */
  function showDigit(digit) {
    return (column) => {
      fontsReady;
      void column.offsetWidth;
      column.style.transform = `translateY(${digit * -10}%)`;
      column.parentElement.style.width = `${digitWidth(digit, column)}em`;
    };
  }
</script>

<span class="big" aria-label={text} role="img">
  {#key shape}
    <span class="digits" aria-hidden="true">
      {#each characters as character}
        {#if /\d/.test(character)}
          <span class="digit"
            ><span {@attach showDigit(character)}>{"0\n1\n2\n3\n4\n5\n6\n7\n8\n9"}</span></span
          >
        {:else}{character}{/if}
      {/each}
    </span>
  {/key}
</span>

<style>
  .digits {
    display: inline-flex;
    white-space: pre;
  }
  .digit {
    display: inline-block;
    height: 1.4em;
    line-height: 1.4em;
    overflow: hidden;
    transition: width 0.5s var(--ease);
  }
  .digit span {
    display: block;
    white-space: pre-line;
    transition: transform 0.5s var(--ease);
  }
</style>
