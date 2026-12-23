/** You press Start, and the page shows at once that it starts. Modal needs a moment for it, and until then a list can
    come in that still says "off". Such an old answer must not bring the old button back. */
const LONGEST_MS = 5000; // after Modal said yes

export class Asked {
  /** Id -> {isOld, until} */
  #waiting = new Map();

  /** Does `work`. Until the list shows it too, `isOld(status)` tells which answers are from before. */
  async during(id, isOld, work) {
    const mine = { isOld, until: Infinity };
    this.#waiting.set(id, mine);
    try {
      await work();
      mine.until = Date.now() + LONGEST_MS;
    } catch (error) {
      if (this.#waiting.get(id) === mine) this.forget(id);
      throw error;
    }
  }

  /** Is this answer from before what you asked? */
  isOld(id, status) {
    const asked = this.#waiting.get(id);
    if (!asked) return false;
    if (asked.until === Infinity) return true;
    if (asked.isOld(status) && Date.now() < asked.until) return true;
    this.forget(id);
    return false;
  }

  forget(id) {
    this.#waiting.delete(id);
  }
}
