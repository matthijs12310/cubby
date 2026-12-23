/** "Modal moved this server" can be closed. This browser remembers for which move, so the next one shows again. */
const KEY = "cubbySeenMoves";

/** Server id -> the time of the move that you closed. */
const seen = $state(read());

function read() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) ?? {};
  } catch {
    return {};
  }
}

export const isMoveSeen = (id, at) => seen[id] === at;

export function closeMove(id, at) {
  seen[id] = at;
  localStorage.setItem(KEY, JSON.stringify(seen));
}
