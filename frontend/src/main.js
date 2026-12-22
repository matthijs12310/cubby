/* The page of the dashboard, in Svelte. It moves here one part at a time.
   Home is here. The other parts are still in web/index.html and web/servers.js. */
import { flushSync, mount } from "svelte";
import Home from "./home/Home.svelte";
import { motion } from "./lib/motion.svelte.js";
import { oldPage } from "./lib/old-page.js";
import { data } from "./lib/data.svelte.js";

mount(Home, { target: document.querySelector("#viewHome") });

// For web/servers.js, until everything is here.
window.cubby = {
  /** Shows new data at once. `still`: nothing moves, for the page as you left it. */
  show(newData, { still = false } = {}) {
    motion.still = still;
    Object.assign(data, newData);
    flushSync();
    motion.still = false;
  },
  /** What the buttons do. */
  connect: (actions) => Object.assign(oldPage, actions),
};
