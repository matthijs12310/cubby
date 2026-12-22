/** A line under the thing it is about. Make one with `new Message()`, and show it with <MessageLine>. */
export class Message {
  /** {text, isError, at}, or null for nothing. */
  current = $state.raw(null);
  #timer;

  /** `at`: when one Message is used for a whole list, the name of the row. */
  show(text, { at = "" } = {}) {
    this.#set({ text, isError: false, at }, 5000);
  }

  /** `stays`: until you call clear(), for something that is typed wrong. */
  error(text, { at = "", stays = false } = {}) {
    this.#set({ text, isError: true, at }, stays ? 0 : 8000);
  }

  /** The message for one row. */
  for(at) {
    return this.current?.at === at ? this.current : null;
  }

  clear() {
    this.current = null;
  }

  #set(message, ms) {
    clearTimeout(this.#timer);
    this.current = message;
    if (ms) this.#timer = setTimeout(() => this.clear(), ms);
  }
}
