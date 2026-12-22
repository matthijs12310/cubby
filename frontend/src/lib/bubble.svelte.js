/** The bubble at a button: a question, or something to pick. There is one at a time. It is drawn by components/Bubble.svelte. */
import Question from "../components/Question.svelte";

export const bubble = $state({ now: null });

/** Opens `Content` in the bubble at an element, with these properties. `Content` also gets `close(value)`.
    Gives that value, or undefined when you close the bubble another way. */
export function openBubble(at, Content, properties = {}) {
  bubble.now?.close();
  return new Promise((done) => {
    const close = (value) => {
      if (bubble.now?.close === close) bubble.now = null;
      if (at.isConnected) at.focus?.({ preventScroll: true });
      done(value);
    };
    bubble.now = { at, Content, properties, close };
  });
}

/** Gives true or false. */
export const ask = async (at, title, text, yes, no = "Keep") =>
  !!(await openBubble(at, Question, { title, text, yes, no }));
