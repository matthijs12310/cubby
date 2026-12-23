/** Numbers and states as words. */

export const dollars = (amount) => "$" + amount.toFixed(2);

/** {low, high} -> "$0.05/h" or "$0.05-0.20/h" */
export function priceText({ low, high }) {
  if (dollars(low) === dollars(high)) return `${dollars(low)}/h`;
  return `${dollars(low)}-${high.toFixed(2)}/h`;
}

export function fileSize(bytes) {
  if (bytes > 1 << 30) return `${(bytes / (1 << 30)).toFixed(1)} GB`;
  if (bytes > 1 << 20) return `${(bytes / (1 << 20)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** A time in seconds -> "21 Dec 2026, 14:05", as your browser writes it. */
export const dateAndTime = (time) =>
  new Date(time * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

/** A time in seconds -> "Today 14:05", "Yesterday 14:05" or "21 Dec 14:05". */
export function shortDate(time) {
  const date = new Date(time * 1000);
  const clock = date.toLocaleTimeString([], { timeStyle: "short" });
  const midnight = new Date().setHours(0, 0, 0, 0);
  const days = Math.round((midnight - new Date(date).setHours(0, 0, 0, 0)) / 86_400_000);
  if (days <= 0) return `Today ${clock}`;
  if (days === 1) return `Yesterday ${clock}`;
  const isThisYear = date.getFullYear() === new Date().getFullYear();
  const day = { day: "numeric", month: "short", ...(!isThisYear && { year: "numeric" }) };
  return `${date.toLocaleDateString([], day)} ${clock}`;
}

/** How long ago a time in seconds is. */
export function timeSince(time) {
  const seconds = Math.max(0, Date.now() / 1000 - time);
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1)} h`;
}

/** How long something was on, like "3 h 12 min". */
export function timeBetween(start, end) {
  const minutes = Math.max(1, Math.round((end - start) / 60));
  const rest = minutes % 60;
  return [minutes >= 60 && `${Math.floor(minutes / 60)} h`, rest && `${rest} min`].filter(Boolean).join(" ");
}

/** The same text for every number, to see if only a number changed. */
export const withoutNumbers = (text) => String(text).replace(/\d+/g, "0");

export const SERVER_STATUS = {
  stopped: "Off",
  preparing: "Preparing",
  starting: "Starting",
  running: "Running",
  stopping: "Stopping",
  restarting: "Restarting",
  error: "Error",
};

export const DESKTOP_STATUS = {
  stopped: "Off",
  starting: "Starting",
  running: "Running",
  saving: "Stopping",
  error: "Error",
};

/** The color of a status, a class in web/style.css: green, red, none, or yellow while something happens. */
export const statusColor = (status) => ({ running: "on", stopped: "", error: "bad" })[status] ?? "busy";
