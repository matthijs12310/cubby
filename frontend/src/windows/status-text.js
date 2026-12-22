import { timeSince, WINDOWS_STATUS } from "../lib/text.js";

/** The line under the name, like "Running, on for 12 min". */
export function statusText(windows) {
  const label = WINDOWS_STATUS[windows.status] || windows.status;
  if (windows.status !== "running") return label;
  const onFor = windows.ready_at ? `, on for ${timeSince(windows.ready_at)}` : "";
  return label + onFor + whenItStops(windows);
}

/** Only when that is soon, or when nobody uses it. */
function whenItStops({ idle_min, last_active_at, max_hours, started_at }) {
  const now = Date.now() / 1000;
  if (idle_min > 0 && last_active_at) {
    const unused = now - last_active_at;
    const left = Math.max(0, Math.ceil(idle_min - unused / 60));
    if (unused > 60) return `, unused, stops in ${left} min`;
  }
  if (max_hours && started_at) {
    const left = started_at + max_hours * 3600 - now;
    if (left < 3600) return `, stops in ${Math.max(0, Math.round(left / 60))} min`;
  }
  return "";
}
