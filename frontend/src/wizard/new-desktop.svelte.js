/** The choices for one new desktop, and in which step of the wizard you are. Like NewServer, with fewer steps. */
import { data } from "../lib/data.svelte.js";
import { systemOf } from "../lib/desktops.svelte.js";
import { Message } from "../lib/message.svelte.js";

export class NewDesktop {
  isDesktop = true;
  isForSettings = false;
  isComplete = true;
  draft = null;

  step = $state("");
  position = $state(0);
  before = $state.raw(null);
  progress = $state.raw(null);
  #message = new Message();

  name = $state("");
  system = $state("");
  look = $state("xfce");
  size = $state("s");

  isBusy = $derived(!!this.progress);
  cost = $derived(systemOf(this.system)?.sizes.find(({ id }) => id === this.size)?.cost_hour);
  steps = $derived(
    this.isLinux
      ? ["service", "distro", "look", "desktopSize", "summary"]
      : ["service", "desktopSize", "summary"],
  );
  /** The name it gets when you type nothing. */
  automaticName = $derived.by(() => {
    const name = systemOf(this.system)?.name ?? "Desktop";
    const taken = data.desktops.map((desktop) => desktop.name);
    let number = 1;
    while (taken.includes(number > 1 ? `${name} ${number}` : name)) number += 1;
    return number > 1 ? `${name} ${number}` : name;
  });

  /** `position` goes on from the step before, so the first one comes in from the right side. */
  constructor(isLinux, position) {
    this.isLinux = isLinux;
    this.system = isLinux ? "ubuntu" : "windows";
    this.position = position + 1;
    this.step = this.steps[1];
  }

  goTo(step, direction) {
    this.clearErrors();
    this.step = step;
    this.position += direction;
  }

  rememberChoices() {
    const { system, look, size } = this;
    this.before = { system, look, size };
  }
  undoChoices() {
    Object.assign(this, this.before);
  }

  showError(at, text, stays = false) {
    this.#message.error(text, { at, stays });
  }
  errorAt(at) {
    return this.#message.for(at);
  }
  clearErrors() {
    this.#message.clear();
  }

  save() {} // there is no draft

  toRequest() {
    const { system, look, size } = this;
    return { name: this.name.trim() || this.automaticName, system, look, size };
  }
}
