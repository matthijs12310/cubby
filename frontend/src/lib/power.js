/** What PowerButton shows for a service: {power, label, progress}. */
import { SERVER_STATUS } from "./text.js";

export const isOff = (status) => status === "stopped" || status === "error";

export function serverPower({ status, progress }) {
  const power = { running: "on", stopping: "stopping", stopped: "off", error: "off" }[status] ?? "starting";
  return { power, label: SERVER_STATUS[status] || status, progress };
}

export function windowsPower({ status, progress }, isStopping) {
  const power = isOff(status) ? "off" : isStopping ? "stopping" : status === "running" ? "on" : "starting";
  return {
    power,
    label: isStopping ? "Stopping" : "Starting",
    progress: isStopping && status !== "saving" ? 0 : progress,
  };
}
