import CopyByHand from "../components/CopyByHand.svelte";
import { openBubble } from "./bubble.svelte.js";

/** Copies a text. The words on the button roll to "Copied" (.done in web/style.css).
    `what` is the name of the text, like "Address". */
export async function copyText(text, button, what) {
  try {
    await navigator.clipboard.writeText(text);
    button.classList.add("done");
    setTimeout(() => button.classList.remove("done"), 1400);
  } catch {
    openBubble(button, CopyByHand, { what, text });
  }
}
