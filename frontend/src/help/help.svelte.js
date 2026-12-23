/** The panel with the guides: open or not, and which guide. The guides are in web/guides.md. */
import { flushSync } from "svelte";
import { page } from "../lib/page.svelte.js";
import { makeRoom } from "./make-room.js";
import { readGuides } from "./read-guides.js";

const phone = matchMedia("(max-width:760px)");
const address = document.querySelector("#app").dataset.guides;

class Help {
  isOpen = $state(false);
  /** The name of the guide that is open, or "" for the list. */
  guideName = $state("");
  isMoreOpen = $state(false);
  /** null until they are loaded. */
  guides = $state.raw(null);
  problem = $state("");
  /** The question mark that opened it: the keyboard goes back there. */
  openedBy = null;
  #loading = null;

  /** The page that you look at: "home", "files", "desktop", or a tab of a server. */
  get pageName() {
    return page.name === "minecraft" ? page.tab : page.name;
  }
  get guide() {
    return this.guides?.find(({ name }) => name === this.guideName);
  }

  load() {
    this.#loading ||= fetch(address)
      .then((answer) => {
        if (!answer.ok) throw new Error(answer.status);
        return answer.text();
      })
      .then((text) => (this.guides = readGuides(text)))
      .catch(() => {
        this.#loading = null;
        this.problem = "The guides did not load. Close and try again.";
      });
  }

  toggle(button) {
    if (this.isOpen) return this.close();
    this.openedBy = button;
    this.guideName = "";
    this.isMoreOpen = false;
    this.problem = "";
    this.load();
    this.#set(true);
  }

  /** Opens one guide, from the search. */
  show(name) {
    this.guideName = name;
    if (this.isOpen) return;
    this.openedBy = null;
    this.#set(true);
  }

  close() {
    if (this.isOpen) this.#set(false);
  }

  #set(isOpen) {
    makeRoom(() => {
      flushSync(() => (this.isOpen = isOpen));
      document.documentElement.classList.toggle("helping", isOpen);
    });
  }

  // ---- a refresh keeps the panel

  recall() {
    let kept;
    try {
      kept = JSON.parse(sessionStorage.cubbyHelp);
    } catch {
      return;
    }
    delete sessionStorage.cubbyHelp;
    if (!kept?.guides || kept.address !== address || phone.matches) return;
    this.guideName = kept.guideName;
    this.isMoreOpen = kept.isMoreOpen;
    this.guides = kept.guides;
    this.#loading = Promise.resolve();
    this.isOpen = true;
    document.documentElement.classList.add("helping");
  }

  remember() {
    if (!this.isOpen || phone.matches) return;
    const { guideName, isMoreOpen, guides } = this;
    try {
      sessionStorage.cubbyHelp = JSON.stringify({ address, guideName, isMoreOpen, guides });
    } catch {
      // No room: it is closed after the refresh.
    }
  }
}

export const help = new Help();
addEventListener("pagehide", () => help.remember());
