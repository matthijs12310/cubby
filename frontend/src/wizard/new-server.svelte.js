/** The choices for one new server, and in which step of the wizard you are.
    In the settings of a server the same steps are used to change only its join address. */
import { api } from "../lib/api.js";
import { data } from "../lib/data.svelte.js";
import {
  ADDRESSES,
  costPerHour,
  customSize,
  gameOf,
  isTerraria,
  kindOf,
  MINEKUBE_ENDING,
  minekubeProblem,
  playersThatFit,
  sizesOf,
} from "../lib/minecraft.js";
import { Message } from "../lib/message.svelte.js";
import { loadServers } from "../lib/servers.svelte.js";

const BIGGEST_FIXED_SIZE_MB = 6144;
const RAILWAY_ADDRESS = /^[a-z0-9-]+(\.[a-z0-9-]+)+(:\d{1,5})?$/i;

/** The choices that you can change from the last step. Back there undoes them. */
const EDITABLE = [
  "kind",
  "version",
  "size",
  "memoryGB",
  "cpu",
  "world",
  "worldFile",
  "worldSize",
  "worldMode",
  "address",
  "starter",
];

export class NewServer {
  // ---- where you are
  step = $state("service");
  /** Goes up with every step forward and down with every step back, so a step knows from which side it comes in. */
  position = $state(0);
  /** You came here from the last step to change one thing: what the choices were then. */
  before = $state.raw(null);
  /** For errors in a step. */
  #message = new Message();

  // ---- the choices
  name = $state("");
  /** The name it gets when you type nothing. */
  automaticName = $state("");
  icon = $state("");
  /** Your own picture: {image, game}. It is sent when the server is made. */
  picture = $state.raw(null);
  kind = $state("paper");
  version = $state("latest");
  size = $state("small");
  /** Only for the size "huge". */
  memoryGB = $state(12);
  cpu = $state(8);
  mode = "flex";
  world = $state("new");
  worldFile = $state.raw(null);
  /** Only for Terraria. */
  worldSize = $state("medium");
  worldMode = $state("classic");
  /** "" is not chosen yet. */
  address = $state("");
  minekubeName = $state("");
  whitelist = $state(true);
  /** The names of the players who can join, as you typed them. */
  allowed = $state("");
  starter = $state("link");
  railwayAddress = $state("");

  // ---- accounts at playit.gg and Railway
  /** The last answer of dashboard/playit_setup.py: {step, problem, url, address} */
  playit = $state.raw({ step: "" });
  isRailwayOpened = $state(false);
  railwayError = $state("");

  // ---- making it
  /** playit.gg, Railway and a world need a server that exists. So it is made as a "draft" when one of them is used. */
  draft = $state.raw(null);
  /** What it is doing now: {text, part}. `part` is 0 to 1. */
  progress = $state.raw(null);
  /** The file that is already uploaded, and the one that is already in the server. For when you try again. */
  uploaded = null;
  placedFile = null;

  // ---- only for the settings
  isForSettings = false;
  addressBefore = "";
  restartNow = false;

  isBusy = $derived(!!this.progress);
  /** For memory and CPU. */
  machine = $derived(
    this.size === "huge"
      ? customSize(this.memoryGB, this.cpu)
      : sizesOf(this).find((size) => size.id === this.size),
  );
  cost = $derived(costPerHour(this.machine, this.mode, data.pricing));
  players = $derived(playersThatFit(this.machine));
  minekubeProblem = $derived(minekubeProblem(this.kind, this.version));
  isPlayitConnected = $derived(!!this.draft?.playit_address);
  isRailwayConnected = $derived(!!this.draft?.gate_token && RAILWAY_ADDRESS.test(this.railwayAddress.trim()));
  isComplete = $derived(
    !(this.world === "import" && !this.worldFile) &&
      !(this.address === "playit" && !this.isPlayitConnected) &&
      !(this.starter === "railway" && !this.isRailwayConnected),
  );

  /** All steps for these choices. A choice that needs more gets its own step right after it. */
  isTerraria = $derived(isTerraria(this));
  steps = $derived([
    "service",
    "kind",
    ...(this.isTerraria ? [] : ["version"]),
    "size",
    ...(this.size === "huge" ? ["customSize"] : []),
    ...(this.isTerraria ? ["worldSize", "worldMode"] : ["world"]),
    "address",
    ...(this.address === "playit" || this.address === "minekube" ? [this.address] : []),
    "starter",
    ...(this.starter === "railway" ? ["railway"] : []),
    "summary",
  ]);

  /** What friends type in Minecraft. An example when the address is not known yet. */
  joinAddress = $derived.by(() => {
    if (this.address === "playit" && this.isPlayitConnected) return this.draft.playit_address;
    if (this.address === "minekube") return this.minekubeName + MINEKUBE_ENDING;
    return ADDRESSES.find(({ id }) => id === (this.address || "modal")).example.join("");
  });

  #saveTimer;
  /** The last time the draft was saved. */
  #saving = Promise.resolve();
  #making = null;

  /** `draft`: a server that is not finished, to go on with. */
  constructor(draft = null, kind = "paper") {
    this.kind = kind;
    this.automaticName = freeName(gameOf(this));
    if (this.isTerraria) this.icon = "tree";
    if (draft) this.#fillIn(draft);
  }

  static forSettings(server) {
    const form = new NewServer(server);
    form.isForSettings = true;
    form.addressBefore = server.address || "modal";
    form.step = "address";
    return form;
  }

  #fillIn(draft) {
    const isCustom = draft.ram_mb > BIGGEST_FIXED_SIZE_MB;
    const needsPlayit = draft.draft === "playit";
    this.draft = draft;
    this.name = draft.name;
    this.icon = draft.icon || "";
    this.kind = kindOf(draft).id;
    this.version = draft.version || "latest";
    this.mode = draft.mode;
    this.size = isCustom
      ? "huge"
      : sizesOf(draft).find((size) => size.ram_mb === draft.ram_mb)?.id || "small";
    if (isCustom) {
      this.memoryGB = draft.ram_mb / 1024;
      this.cpu = draft.cpu;
    }
    this.worldSize = draft.props?.["world-size"] || "medium";
    this.worldMode = draft.props?.["world-mode"] || "classic";
    this.address = needsPlayit ? "playit" : draft.address;
    this.minekubeName = draft.minekube_name || "";
    this.whitelist = draft.address !== "minekube" || !!draft.props["white-list"];
    this.allowed = (draft.allow || []).join(", ");
    this.starter = draft.gate_token ? "railway" : "link";
    this.railwayAddress = draft.gate_address || "";
    this.isRailwayOpened = !!draft.gate_token;
    // Go on at the first thing that is not finished.
    if (needsPlayit && !draft.playit_address) this.step = "playit";
    else if (draft.gate_token && !draft.gate_address) this.step = "railway";
    else this.step = "summary";
  }

  goTo(step, direction) {
    this.clearErrors();
    this.step = step;
    this.position += direction;
  }

  rememberChoices() {
    this.before = Object.fromEntries(EDITABLE.map((name) => [name, this[name]]));
  }

  undoChoices() {
    Object.assign(this, this.before);
  }

  /** `at` is the place: "footer", or the name of a field. An error at a field stays until you type in it. */
  showError(at, text, stays = false) {
    this.#message.error(text, { at, stays });
  }

  errorAt(at) {
    return this.#message.for(at);
  }

  clearErrors() {
    this.#message.clear();
  }

  /** The typed names as a list. Only Minekube needs them. */
  get allowedPlayers() {
    if (this.address !== "minekube" || !this.whitelist) return [];
    return this.allowed.split(/[\s,;]+/).filter(Boolean);
  }

  /** Checks what is typed in the Minekube step. */
  isMinekubeRight() {
    this.minekubeName = this.minekubeName
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
    if (this.minekubeName.length < 4) {
      this.showError("minekubeName", "At least 4 letters or numbers", true);
      return false;
    }
    const wrong = this.allowedPlayers.find((name) => !/^\w{1,16}$/.test(name));
    if (wrong) {
      this.showError("allowed", `This is not a player name: ${wrong.slice(0, 20)}`, true);
      return false;
    }
    return true;
  }

  // ---- the draft

  /** The choices as dashboard/routes/servers.py wants them. */
  toRequest({ isDraft }) {
    const isMinekube = this.address === "minekube";
    const { ram_mb, cpu, cpu_min } = this.machine;
    return {
      name: this.name.trim() || this.automaticName,
      icon: this.icon,
      kind: this.kind,
      version: this.version,
      ram_mb,
      cpu,
      cpu_min,
      mode: this.mode,
      address: this.address || "modal",
      minekube_name: isMinekube ? this.minekubeName : "",
      allow: this.allowedPlayers,
      props: this.isTerraria
        ? {
            "max-players": { small: 4, large: 20 }[this.size] || 8,
            "world-size": this.worldSize,
            "world-mode": this.worldMode,
          }
        : {
            "white-list": isMinekube && this.whitelist,
            "max-players": { large: 25, huge: this.players }[this.size] || 10,
          },
      draft: isDraft && (this.address === "playit" ? "playit" : "yes"),
    };
  }

  /** Makes the server if it is not there yet. Two clicks at once share one request. */
  async makeDraft() {
    if (this.draft) return this.draft;
    this.#making ||= api("POST", "/api/mc/servers", this.toRequest({ isDraft: true })).finally(
      () => (this.#making = null),
    );
    const { server } = await this.#making;
    this.draft ||= server;
    loadServers();
    return this.draft;
  }

  /** Keeps the choices of a draft, so you can go on after a refresh. */
  save() {
    if (!this.draft || this.isForSettings) return;
    clearTimeout(this.#saveTimer);
    this.#saveTimer = setTimeout(() => (this.#saving = this.#saveNow().catch(() => {})), 700);
  }

  async #saveNow() {
    const url = `/api/mc/servers/${this.draft.id}`;
    await api("PATCH", url, this.toRequest({ isDraft: true }));
    if (this.starter === "railway" && this.isRailwayConnected)
      await api("POST", `${url}/gate`, { address: this.railwayAddress.trim() });
  }

  /** No more saving after this. It waits for the last one, or that could undo something later. */
  async stopSaving() {
    clearTimeout(this.#saveTimer);
    await this.#saving;
  }
}

/** "Minecraft server 1", or the first number that is still free. */
export function freeName(game) {
  const used = new Set(data.servers.map((server) => server.name.toLowerCase()));
  let number = 1;
  while (used.has(`${game} server ${number}`.toLowerCase())) number += 1;
  return `${game} server ${number}`;
}
