/** Numbers and states as words. */

const dollars = (amount) => "$" + amount.toFixed(2);

/** {low, high} -> "$0.05/h" or "$0.05-0.20/h" */
export function priceText({ low, high }) {
  if (dollars(low) === dollars(high)) return `${dollars(low)}/h`;
  return `${dollars(low)}-${high.toFixed(2)}/h`;
}

/** How long ago a time in seconds is. */
export function timeSince(time) {
  const seconds = Math.max(0, Date.now() / 1000 - time);
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min`;
  return `${(seconds / 3600).toFixed(1)} h`;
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

export const WINDOWS_STATUS = {
  stopped: "Off",
  starting: "Starting",
  running: "Running",
  saving: "Stopping",
  error: "Error",
};

/** The color of a status, a class in web/style.css: green, red, none, or yellow while something happens. */
export const statusColor = (status) => ({ running: "on", stopped: "", error: "bad" })[status] ?? "busy";
