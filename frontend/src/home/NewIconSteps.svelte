<!-- In the bubble: how you replace the icon on the home screen. -->
<script>
  import Path from "../components/Path.svelte";

  let { isApple, close } = $props();

  const steps = $derived([
    isApple
      ? ["Open this page in Safari", "Press Share, maybe under the ..."]
      : ["Open the menu of Chrome", "The three dots at the top"],
    [isApple ? "Pick Add to Home Screen" : "Pick Add to home screen", "Now you have the new icon"],
    ["Delete the old icon", "Hold it, then remove it"],
  ]);
</script>

<b>A new icon</b>
<Path {steps} />
<button type="button" class="btn" onclick={() => close(true)}>Done</button>

<style>
  .btn {
    width: 100%;
  }
</style>
