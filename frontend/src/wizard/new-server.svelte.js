/** The choices for one new server, and in which step of the wizard you are.
    In the settings of a server the same steps are used to change only its join address. */
import { takeMinekubeName } from "../lib/minekube.js";
import { api } from "../lib/api.js";
import { data } from "../lib/data.svelte.js";
import {
  ADDRESSES,
  costPerHour,
  customSize,
  gameOf,
  cleanMinekubeName,
  isBedrock,
  minekubeNameProblem,
  isTerraria,
  kindOf,
  MINEKUBE_ENDING,
  minekubeProblem,
  sizesOf,
} from "../lib/minecraft.js";
import { Message } from "../lib/message.svelte.js";
import { canLetOthersIn, riskyVersions } from "../lib/other-versions.js";
import { loadServers } from "../lib/servers.svelte.js";
import { fromJoins, toJoins } from "./joins.js";

const BIGGEST_FIXED_SIZE_MB = 6144;

/** The choices that you can change from the last step. Back there undoes them. */
const EDITABLE = [
  "kind",
  "version",
  "joins",
  "risky",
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
  /** Who can join, see joins.js. */
  joins = $state("own");
  /** Also the versions that are easy to abuse. */
  risky = $state(false);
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
  /** Bedrock players can join a Java server too, through playit.gg. */
  bedrock = $state(false);
  minekubeName = $state("");
  whitelist = $state(true);
  /** The names of the players who can join. */
  allowed = $state.raw([]);
  /** A name that is not in that list yet. */
  typedPlayer = $state("");
  starter = $state("link");

  // ---- the account at playit.gg
  /** The last answer of dashboard/playit_setup.py: {step, problem, url, address} */
  playit = $state.raw({ step: "" });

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
  /** Minekube is being asked for the name. */
  isChecking = $state(false);

  isBusy = $derived(!!this.progress);
  /** For memory and CPU. */
  machine = $derived(
    this.size === "huge"
      ? customSize(this.memoryGB, this.cpu)
      : sizesOf(this).find((size) => size.id === this.size),
  );
  cost = $derived(costPerHour(this.machine, this.mode, data.pricing));
  players = $derived(sizesOf(this).find((size) => size.id === this.size)?.players);
  /** The versions that are easy to abuse, if these choices let them in. */
  riskyVersions = $derived(riskyVersions(this, toJoins(this.joins)));
  minekubeProblem = $derived(minekubeProblem(this.kind, this.version));
  isPlayitConnected = $derived(!!this.draft?.playit_address);
  isRailwayConnected = $derived(!!this.draft?.gate_address);
  isComplete = $derived(
    !(this.world === "import" && !this.worldFile) &&
      !(this.address === "playit" && !this.isPlayitConnected) &&
      !(this.starter === "railway" && !this.isRailwayConnected),
  );

  /** All steps for these choices. A choice that needs more gets its own step right after it. */
  isTerraria = $derived(isTerraria(this));
  isBedrock = $derived(isBedrock(this));
  steps = $derived([
    "service",
    "kind",
    ...(this.isTerraria || this.isBedrock ? [] : ["version"]),
    ...(canLetOthersIn(this) ? ["joins"] : []),
    "size",
    ...(this.size === "huge" ? ["customSize"] : []),
    ...(this.isTerraria ? ["worldSize", "worldMode"] : this.isBedrock ? [] : ["world"]),
    ...(this.isBedrock ? [] : ["address"]), // only playit.gg
    ...(this.address === "playit" || this.address === "minekube" ? [this.address] : []),
    "starter",
    ...(this.starter === "railway" ? ["railway"] : []),
    "summary",
  ]);

  /** What friends type in Minecraft. An example when the address is not known yet. */
  /** "" when there is none yet. */
  joinAddress = $derived.by(() => {
    if (this.address === "playit" && this.isPlayitConnected) return this.draft.playit_address;
    return this.address === "minekube" ? this.minekubeName + MINEKUBE_ENDING : "";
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
    form.step = form.isBedrock ? "playit" : "address";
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
    this.joins = fromJoins(draft.joins);
    this.risky = !!draft.joins?.risky;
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
    this.bedrock = !!draft.bedrock && draft.address === "playit";
    this.address = needsPlayit || this.isBedrock ? "playit" : draft.address;
    this.minekubeName = draft.minekube_name || "";
    this.whitelist = draft.address !== "minekube" || !!draft.props["white-list"];
    this.allowed = draft.allow || [];
    this.starter = draft.gate_token ? "railway" : "link";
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

  /** Only Minekube needs them. */
  get allowedPlayers() {
    return this.address === "minekube" && this.whitelist ? this.allowed : [];
  }

  /** Puts the typed names on the list. False when one is not right: then it stays in the field. */
  async addTypedPlayers() {
    const names = this.typedPlayer.split(/[\s,;]+/).filter(Boolean);
    for (const typed of names) {
      if (!/^\w{1,16}$/.test(typed)) {
        this.showError("allowed", `This is not a player name: ${typed.slice(0, 20)}`, true);
        return false;
      }
      const { exists, name } = await api("GET", `/api/mc/account/${typed}`);
      if (exists === false) {
        this.showError("allowed", `There is no Minecraft account called ${typed}`, true);
        return false;
      }
      if (!this.allowed.some((known) => known.toLowerCase() === name.toLowerCase()))
        this.allowed = [...this.allowed, name];
    }
    this.typedPlayer = "";
    this.save();
    return true;
  }

  removePlayer(name) {
    this.allowed = this.allowed.filter((one) => one !== name);
    this.save();
  }

  /** Checks what is typed in the Minekube step. */
  isMinekubeRight() {
    this.minekubeName = cleanMinekubeName(this.minekubeName);
    const problem = minekubeNameProblem(this.minekubeName);
    if (problem) this.showError("minekubeName", problem, true);
    return !problem;
  }

  /** Asks Minekube. If you can have the name, it is yours from now on. */
  async takeMinekubeName() {
    this.isChecking = true;
    try {
      const { id } = await this.makeDraft();
      const { server } = await takeMinekubeName(id, this.minekubeName);
      this.draft = { ...this.draft, minekube_name: server.minekube_name };
      return true;
    } catch (error) {
      this.showError("minekubeName", error.message, true);
      return false;
    } finally {
      this.isChecking = false;
    }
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
      joins: toJoins(this.joins, this.risky),
      ram_mb,
      cpu,
      cpu_min,
      mode: this.mode,
      address: this.address || "modal",
      bedrock: this.bedrock,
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
            "max-players": Math.max(10, this.players),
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
