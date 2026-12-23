/** Which versions of Minecraft can join. In the settings you can choose more exactly. */
import { OLDEST } from "../lib/other-versions.js";

export const JOINS = [
  { id: "own", name: "Only the same version", icon: "cube", about: "Everything works the best" },
  { id: "newer", name: "Also newer", icon: "star", about: "For friends who update first" },
  { id: "all", name: "Newer and older", icon: "users", about: `From ${OLDEST}. Old games miss new blocks` },
];

export const toJoins = (id, risky) => ({ newer: id !== "own", older: id === "all" ? OLDEST : "", risky });
export const fromJoins = (joins) => (joins?.older ? "all" : joins?.newer ? "newer" : "own");
