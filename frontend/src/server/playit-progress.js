/** While playit.gg is being connected to a running server: {text, part}. Else null. */
export function playitProgress(server) {
  if (server.address !== "playit" || server.state.status !== "running") return null;
  if (server.state.playit_step === "test") return { text: "Testing the address", part: 0.95 };
  if (server.state.playit_step === "start") return { text: "Starting playit", part: 0.7 };
  if (server.newPlayit) return { text: "Starting playit", part: 0.25 };
  return null;
}
