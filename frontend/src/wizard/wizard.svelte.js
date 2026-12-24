/** The window for a new server: open and close it, and what its buttons do. The choices are in new-server.svelte.js. */
import { api } from "../lib/api.js";
import { ask } from "../lib/bubble.svelte.js";
import { findServer } from "../lib/data.svelte.js";
import { loadDesktops } from "../lib/desktops.svelte.js";
import { listedServers } from "../lib/listed-servers.svelte.js";
import { gameOf, isBedrock, kindOf, sizesOf } from "../lib/minecraft.js";
import { lessMotion } from "../lib/motion.svelte.js";
import { linkTo, open } from "../lib/page.svelte.js";
import {
  changeServer,
  deleteServer,
  followNewPlayit,
  loadServers,
  restartServer,
} from "../lib/servers.svelte.js";
import { saveSettings, serverMessage } from "../lib/settings.svelte.js";
import { loadVersions } from "../lib/versions.svelte.js";
import { askRestart } from "../lib/ask-power.js";
import { createServer } from "./create-server.js";
import { NewDesktop } from "./new-desktop.svelte.js";
import { freeName, NewServer } from "./new-server.svelte.js";

/** You see your choice for a moment before the next step comes in. */
const SHOW_CHOICE_MS = 200;
const SHOW_PLAYER_MS = 900;

class Wizard {
  form = $state.raw(new NewServer());
  isOpen = $state(false);
  /** Also while the window fades away. */
  isVisible = $state(false);

  /** What the window shows the next time. It waits until the window is gone, so you do not see it change. */
  #nextForm = null;
  /** The choices for a new server, while the window is used for settings. */
  #keptForm = null;
  #nextStepTimer;
  #isBusy = false;

  // ---- open and close

  /** `draft`: a server that is not finished. Without it you go on where you were, if you closed the window before. */
  open(draft = null) {
    this.#useNextForm();
    const { form } = this;
    const isSame = draft ? form.draft?.id === draft.id : !form.draft || form.isBusy;
    if (!isSame) this.form = new NewServer(draft);
    if (this.form.isDesktop) return this.#show();
    if (!this.form.draft) this.form.automaticName = freeName(gameOf(this.form)); // the last one may be taken now
    this.loadVersions();
    this.#show();
  }

  #show() {
    this.isOpen = this.isVisible = true;
  }

  /** In the settings of a server: only the join address. */
  openForAddress(server) {
    this.#useNextForm();
    if (!this.form.isForSettings) this.#keptForm = this.form;
    this.form = NewServer.forSettings(server);
    this.isOpen = this.isVisible = true;
  }

  close() {
    if (!this.isOpen) return;
    clearTimeout(this.#nextStepTimer);
    this.isOpen = false; // a server that is being made goes on
    if (this.form.isForSettings) this.#nextForm = this.#keptForm;
  }

  /** The playit page. A server that is not finished waits in the menu. */
  openAddresses() {
    this.close();
    open(linkTo.playit());
  }

  /** The window is faded away. */
  gone() {
    if (this.isOpen) return;
    const wasForSettings = this.form.isForSettings;
    this.isVisible = false;
    this.#useNextForm();
    if (wasForSettings) loadServers();
  }

  /** This server is finished or deleted: the next one starts empty. */
  #startOver(form) {
    if (this.#keptForm === form) this.#keptForm = new NewServer();
    if (this.form !== form) return;
    this.#nextForm = new NewServer();
    this.close();
    if (!this.isVisible) this.#useNextForm();
  }

  #useNextForm() {
    if (this.#nextForm) this.form = this.#nextForm;
    this.#nextForm = null;
  }

  isShowing(form) {
    return this.isOpen && this.form === form;
  }

  // ---- steps

  /** The first step: a desktop has other steps than a Minecraft server. */
  makeDesktop(system) {
    this.form = new NewDesktop(system, this.form.position);
  }

  /** The first step: a server for a game. `kind` is the first one of that game. */
  makeServer(kind) {
    const { form } = this;
    if (gameOf(form) !== gameOf({ kind })) {
      this.form = new NewServer(null, kind);
      this.form.position = form.position;
    }
    this.loadVersions();
    this.next();
  }

  #backToService() {
    const { position } = this.form;
    this.form = new NewServer();
    this.form.position = position - 1;
  }

  next() {
    const { form } = this;
    clearTimeout(this.#nextStepTimer);
    if (form.step === "address" && !form.address) this.pick("address", "playit"); // the one that is marked
    if (form.step === "minekube") {
      if (form.isMinekubeRight()) this.#finishMinekube(form);
      return;
    }
    this.#goOn(form);
  }

  #goOn(form) {
    if (form.isForSettings) return this.#nextInSettings();
    if (!form.before) return form.goTo(form.steps[form.steps.indexOf(form.step) + 1], 1);

    // You came from the last step, so you go back there. Only something that is still needed comes first.
    const needed = {
      size: form.size === "huge" && "customSize",
      address:
        (form.address === "minekube" && "minekube") ||
        (form.address === "playit" && !form.isPlayitConnected && "playit"),
      starter: form.starter === "railway" && !form.isRailwayConnected && "railway",
    }[form.step];
    if (needed) return form.goTo(needed, 1);
    this.#backToSummary(1);
  }

  /** Can you have this name? And a player can be typed, but not added yet: you see it come on the list. Then the next
      step comes. */
  async #finishMinekube(form) {
    if (this.#isBusy) return;
    this.#isBusy = true;
    try {
      if (!(await form.takeMinekubeName())) return void (form.restartNow = false);
      if (form.whitelist && !form.isForSettings && form.typedPlayer.trim()) {
        if (!(await form.addTypedPlayers())) return;
        await new Promise((resolve) => setTimeout(resolve, SHOW_PLAYER_MS));
      }
      if (this.isShowing(form) && form.step === "minekube") this.#goOn(form);
    } catch (error) {
      form.showError("allowed", error.message);
    } finally {
      this.#isBusy = false;
    }
  }

  back() {
    const { form } = this;
    clearTimeout(this.#nextStepTimer);
    if (form.isForSettings) return form.goTo("address", -1);
    if (form.isBedrock && form.step === "playit" && form.before) return this.#backToSummary(-1);
    if (form.isDesktop && form.steps.indexOf(form.step) === 1 && !form.before) return this.#backToService();
    if (!form.before) return form.goTo(form.steps[form.steps.indexOf(form.step) - 1], -1);

    const belongsTo = { playit: "address", minekube: "address", railway: "starter", customSize: "size" }[
      form.step
    ];
    if (belongsTo) return form.goTo(belongsTo, -1);
    form.undoChoices();
    this.#backToSummary(-1);
  }

  #backToSummary(direction) {
    this.form.before = null;
    this.form.save();
    this.form.goTo("summary", direction);
  }

  /** In the settings: does another step come after picking an address? */
  get hasMoreForAddress() {
    const { form } = this;
    if (form.step !== "address") return false;
    // Pick playit.gg again: its address, and Bedrock.
    return (
      form.address === "minekube" ||
      (form.address === "playit" && (!form.isPlayitConnected || form.addressBefore === "playit"))
    );
  }

  #nextInSettings() {
    const { form } = this;
    if (this.hasMoreForAddress) return form.goTo(form.address, 1);
    return this.#saveAddress(form);
  }

  /** From the last step: change one thing. */
  edit(step) {
    this.form.rememberChoices();
    this.form.goTo(step, -1);
  }

  /** The rest gets what needs no account. */
  skipToSummary() {
    const { form } = this;
    clearTimeout(this.#nextStepTimer);
    if (form.isDesktop) return form.goTo("summary", 1);
    if (!form.isBedrock && (!form.address || (form.address === "playit" && !form.isPlayitConnected)))
      form.address = "modal";
    if (form.starter === "railway" && !form.isRailwayConnected) form.starter = "link";
    form.save();
    form.goTo("summary", 1);
  }

  // ---- choices

  /** `choice` is the name of a field of NewServer, like "kind". */
  pick(choice, value) {
    const { form } = this;
    if (choice === "kind" && form.kind !== value) form.version = "latest"; // the other kind may not have that one
    form[choice] = value;
    if (choice === "kind") {
      if (isBedrock(form)) form.address = "playit";
      if (isBedrock(form) && form.starter === "railway") form.starter = "link";
      if (!sizesOf(form).some(({ id }) => id === form.size)) form.size = "large";
    }
    if (choice === "kind" && kindOf(form).isAlone) {
      form.world = "new";
      form.worldFile = null;
    }
    if (choice === "kind") this.loadVersions(); // so they are there in the next step
    if (form.address === "minekube" && form.minekubeProblem) form.address = "";
    if (form.address === "minekube" && !form.minekubeName) form.minekubeName = randomName();
    if (choice === "world") form.worldFile = null;
    form.save();
    clearTimeout(this.#nextStepTimer);
    if (choice === "joins" && form.riskyVersions) return; // first there is a warning to read
    if (choice === "address") return; // you can read about all of them first, and then press Next
    this.#nextStepTimer = setTimeout(
      () => this.isShowing(form) && this.next(),
      lessMotion.matches ? 0 : SHOW_CHOICE_MS,
    );
  }

  pickWorldFile(file) {
    this.pick("world", "import");
    this.form.worldFile = file;
  }

  /** Something you can have more than one of, so you stay in this step. */
  pickExtra(id) {
    const { form } = this;
    form.extras = form.extras.includes(id) ? form.extras.filter((one) => one !== id) : [...form.extras, id];
  }

  loadVersions() {
    const { form } = this;
    const { kind } = form;
    loadVersions(kind).catch((error) => {
      if (this.isShowing(form) && form.step === "version" && form.kind === kind)
        form.showError("version", error.message);
    });
  }

  // ---- the last step

  async #createDesktop(form) {
    form.progress = { text: "Creating", part: 0.5 };
    try {
      const { id } = await api("POST", "/api/desktops", form.toRequest());
      await loadDesktops();
      const isStillHere = this.isShowing(form);
      this.#startOver(form);
      if (isStillHere) open(linkTo.desktop(id));
    } catch (error) {
      form.progress = null;
      form.showError("footer", `Not created yet: ${error.message}`);
    }
  }

  async create() {
    const { form } = this;
    if (form.isDesktop) return this.#createDesktop(form);
    try {
      await createServer(form);
    } catch (error) {
      form.progress = null;
      form.showError("footer", `Not created yet: ${error.message}`);
      return;
    }
    const isStillHere = this.isShowing(form);
    this.#startOver(form);
    await loadServers();
    if (isStillHere) open(linkTo.server(form.draft.id));
  }

  async deleteDraft(button) {
    const { form } = this;
    if (!(await ask(button, "Delete this server?", "", "Delete"))) return;
    const isListed = listedServers().some((server) => server.id === form.draft.id);
    form.stopSaving();
    this.#startOver(form);
    deleteServer(form.draft, { isHidden: !isListed }).catch((error) => serverMessage.error(error.message));
  }

  // ---- settings

  async restartNow(button) {
    const { form } = this;
    if (!(await askRestart(findServer(form.draft.id), button))) return;
    form.restartNow = true;
    this.next();
  }

  async #saveAddress(form) {
    const change = { address: form.address };
    if (form.address === "minekube") {
      change.minekube_name = form.minekubeName;
      change.props = { "white-list": form.whitelist };
    }
    try {
      await saveSettings();
      const { server } = await api("PATCH", `/api/mc/servers/${form.draft.id}`, change);
      if (this.isShowing(form)) this.close();
      changeServer(server.id, server);
      this.#useNewAddress(server, form.restartNow && form.address === "minekube");
    } catch (error) {
      form.showError("footer", error.message);
    }
  }

  /** Only playit.gg can start without a restart. */
  #useNewAddress({ id, address }, isRestart) {
    if (address === "playit") followNewPlayit(id);
    if (isRestart) restartServer(id).catch((error) => serverMessage.error(error.message));
  }
}

const randomName = () => `mc-${Math.random().toString(36).slice(2, 6).padEnd(4, "0")}`;

export const wizard = new Wizard();
