<!-- Something that you must know: what is wrong, why, and a button that solves it. For the answer to a press there is
     MessageLine, which looks the same but smaller. -->
<script>
  import { openDown } from "../lib/motion.svelte.js";
  import Icon from "./Icon.svelte";

  const ICONS = { bad: "alert", warn: "alert", info: "info" };

  let {
    /** "bad" (red), "warn" (yellow) or "info" */
    kind = "warn",
    title,
    text = "",
    icon = ICONS[kind],
    /** The button. It may draw nothing. */
    children,
    ...attributes
  } = $props();
</script>

<div class="notice {kind}" role={kind === "bad" ? "alert" : "status"} transition:openDown {...attributes}>
  <span class="sign"><Icon name={icon} size={20} /></span>
  <div class="words">
    <b>{title}</b>
    {#if text}<span class="dim">{text}</span>{/if}
  </div>
  {#if children}<div class="action">{@render children()}</div>{/if}
</div>
