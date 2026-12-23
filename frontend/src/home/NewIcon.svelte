<!-- After a move, on a phone: the icon on the home screen still opens the old Cubby. No website can change that icon, so
     this tells how to do it yourself. -->
<script module>
  const isApple =
    /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  const isPhone = isApple || /Android/.test(navigator.userAgent);
  /** You opened it with its new icon. */
  const isApp = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
</script>

<script>
  import Notice from "../components/Notice.svelte";
  import { openBubble } from "../lib/bubble.svelte.js";
  import NewIconSteps from "./NewIconSteps.svelte";

  let isDone = $state(!!localStorage.cubbyNewIcon);

  async function show(event) {
    if (!(await openBubble(event.currentTarget, NewIconSteps, { isApple }))) return;
    localStorage.cubbyNewIcon = "done";
    isDone = true;
  }
</script>

{#if isPhone && !isApp && !isDone}
  <Notice
    kind="info"
    icon="phone"
    title="Cubby on your home screen?"
    text="That icon still opens your old Cubby."
  >
    <button type="button" class="btn compact" onclick={show}>Replace it</button>
  </Notice>
{/if}
