/* The page of the dashboard, in Svelte. It moves here one part at a time.
   Home and the window for a new server are here. The other parts are still in web/index.html and web/servers.js. */
import { flushSync, mount } from "svelte";
import Home from "./home/Home.svelte";
import { data } from "./lib/data.svelte.js";
import * as minecraft from "./lib/minecraft.js";
import { motion } from "./lib/motion.svelte.js";
import { oldPage } from "./lib/old-page.js";
import { uploadWorld, zipProblem } from "./lib/upload-world.js";
import { isExperimental, loadVersions } from "./lib/versions.svelte.js";
import { wizard } from "./wizard/wizard.svelte.js";
import Wizard from "./wizard/Wizard.svelte";

mount(Home, { target: document.querySelector("#viewHome") });
mount(Wizard, { target: document.querySelector("#wizard") });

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

  openWizard: (draft) => wizard.open(draft),
  changeAddress: (server) => wizard.openForAddress(server),
  isWizardOpen: () => wizard.isOpen,

  minecraft,
  loadVersions,
  isExperimental,
  uploadWorld,
  zipProblem,
};
