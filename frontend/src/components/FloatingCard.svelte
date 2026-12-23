<!-- A small card that lies on the page, at the bottom: a sign, what is going on, and buttons.
     Who uses it says where it is, with a `div` around it. -->
<script>
  import Icon from "./Icon.svelte";

  let {
    /** "good" (green), "warn" (yellow) or "bad" (red) */
    kind = "good",
    icon,
    title,
    text = "",
    /** The buttons. */
    children,
  } = $props();
</script>

<div class="floating {kind}" role={kind === "bad" ? "alert" : "status"}>
  <span class="sign"><Icon name={icon} size={18} /></span>
  <span class="words"
    ><b>{title}</b>{#if text}<span class="dim">{text}</span>{/if}</span
  >
  <span class="buttons">{@render children?.()}</span>
</div>

<style>
  .floating {
    --tone: var(--accent);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 10px 13px;
    width: max-content;
    max-width: 100%;
    margin: 0 auto;
    padding: 11px 12px 11px 14px;
    background: var(--card);
    border: 1px solid color-mix(in srgb, var(--tone) 60%, var(--card));
    border-radius: 14px;
    box-shadow: 0 10px 34px rgb(0 0 0 / 0.45);
  }
  .warn {
    --tone: var(--warn);
  }
  .bad {
    --tone: var(--stop);
  }
  .sign {
    flex: none;
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    color: var(--tone);
    background: color-mix(in srgb, var(--tone) 16%, var(--card));
    border-radius: 10px;
  }
  .words {
    flex: 1;
    display: grid;
    min-width: min(190px, 60%);
    padding-right: 10px;
  }
  .buttons {
    display: flex;
    gap: 8px;
  }
</style>
