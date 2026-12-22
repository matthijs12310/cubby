import { timeSince, DESKTOP_STATUS } from "../lib/text.js";

/** The line under the name, like "Running, on for 12 min". */
export function statusText(desktop) {
  const label = DESKTOP_STATUS[desktop.status] || desktop.status;
  if (desktop.status !== "running") return label;
  const onFor = desktop.ready_at ? `, on for ${timeSince(desktop.ready_at)}` : "";
  return label + onFor + whenItStops(desktop);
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
