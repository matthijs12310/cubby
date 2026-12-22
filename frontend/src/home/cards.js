/** Makes the cards on Home from the data: what a card says, for a Minecraft server and for Windows.

    A card has: key, name, link, status, color, price, power (for PowerButton), and
    figuresOff and figuresOn: three figures {value, label, part}. `part` (0 to 1) is for the bar under it. */
import { priceText, SERVER_STATUS, statusColor, timeSince, WINDOWS_STATUS } from "../lib/text.js";

const inGB = (megabytes) => megabytes / 1024;
const isOff = (status) => status === "stopped" || status === "error";

export function serverCard(server, latest) {
  const { state } = server;
  const maxPlayers = state.max_players || server.props?.["max-players"] || 20;
  const card = {
    key: server.id,
    server,
    name: server.name,
    link: `#minecraft/${server.id}`,
    price: priceText(server.cost_hour),
    figuresOff: [
      { value: maxPlayers, label: "slots" },
      { value: `${inGB(server.ram_mb)} GB`, label: "memory" },
      { value: versionOf(server, latest), label: "version" },
    ],
  };
  if (server.deleting) {
    if (server.draft) card.price = "";
    return {
      ...card,
      status: "Deleting",
      color: "bad",
      deleting: true,
      draft: server.draft,
      power: { power: "off" },
    };
  }
  if (server.draft) return { ...card, status: "Not finished", color: "", price: "", draft: true };

  const isOn = state.status === "running";
  const step = state.status === "error" ? state.error : isOn || isOff(state.status) ? "" : state.step;
  const label = SERVER_STATUS[state.status] || state.status;
  return {
    ...card,
    status: step || label,
    color: statusColor(state.status),
    costs: isOff(state.status) ? null : server.cost_hour,
    figuresOn: isOn ? serverFigures(server, maxPlayers) : null,
    address:
      isOn && state.join && !isTestingPlayit(server) ? state.join[server.address] || state.join.modal : "",
    power: {
      power: isOff(state.status)
        ? "off"
        : isOn
          ? "on"
          : state.status === "stopping"
            ? "stopping"
            : "starting",
      label,
      progress: state.progress,
    },
  };
}

function versionOf(server, latest) {
  const known = [server.state?.version, server.version, latest[server.kind || "paper"]];
  return known.find((version) => version && version !== "latest") || "Latest";
}

function serverFigures(server, maxPlayers) {
  const { players = [], cpu_used: cpu, mem_used: memory } = server.state;
  const online = players?.length ?? 0;
  const cpuPart = cpu == null ? 0 : cpu / server.cpu;
  return [
    { value: `${online}/${maxPlayers}`, label: "players", part: online / maxPlayers },
    {
      value: cpu == null ? "-" : `${Math.min(100, Math.round(cpuPart * 100))}%`,
      label: "CPU",
      part: cpuPart,
    },
    {
      value: memory == null ? "-" : inGB(memory).toFixed(1),
      label: `of ${inGB(server.ram_mb)} GB`,
      part: memory == null ? 0 : memory / server.ram_mb,
    },
  ];
}

/** A new playit.gg address does not work yet in the first seconds. */
const isTestingPlayit = (server) =>
  server.address === "playit" && (server.newPlayit || !!server.state.playit_step);

export function windowsCard(windows, pickedSize, isStopping) {
  const { status } = windows;
  const size = windows.sizes?.[isOff(status) ? pickedSize : windows.size || pickedSize];
  const machine = [
    { value: size?.cpu ?? "-", label: "CPU" },
    { value: size ? `${inGB(size.memory)} GB` : "-", label: "memory" },
  ];
  const step = status === "error" ? windows.error : status === "starting" ? windows.step : "";
  return {
    key: "win",
    name: "Windows",
    link: "#windows",
    status: step || WINDOWS_STATUS[status] || status,
    color: statusColor(status),
    price: size ? priceText(size.cost_hour) : "",
    costs: isOff(status) ? null : (size?.cost_hour ?? { low: 0, high: 0 }),
    figuresOff: [...machine, { value: windows.disk ? "Yes" : "No", label: "saved files" }],
    figuresOn:
      status === "running"
        ? [...machine, { value: windows.ready_at ? timeSince(windows.ready_at) : "-", label: "on for" }]
        : null,
    power: {
      power: isOff(status) ? "off" : isStopping ? "stopping" : status === "running" ? "on" : "starting",
      label: isStopping ? "Stopping" : "Starting",
      progress: isStopping && status !== "saving" ? 0 : windows.progress,
    },
  };
}
