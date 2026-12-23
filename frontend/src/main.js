/** The page of the dashboard starts here. web/index.html has the big cube that you see first, and an empty #app. */
import { flushSync, mount, tick } from "svelte";
import App from "./App.svelte";
import { help } from "./help/help.svelte.js";
import { wait } from "./lib/api.js";
import { isOpening, partsAreReady, showPage, startOpening } from "./lib/opening.js";
import { holdStill, moveAgain } from "./lib/motion.svelte.js";
import { refresh } from "./lib/refresh.js";
import { recall, rememberWhenClosed } from "./lib/remember.js";
import { startServiceWorker } from "./lib/service-worker.js";
import { lookForUpdate, lookWhenYouComeBack, tellIfUpdated } from "./lib/update.svelte.js";
import { wizard } from "./wizard/wizard.svelte.js";

const app = document.querySelector("#app");

// After a refresh: the page as you left it, and nothing moves.
const scrollBack = recall();
help.recall();
if (scrollBack) holdStill();
lookForUpdate(app.dataset.version);
lookWhenYouComeBack(app.dataset.version);
mount(App, { target: app, props: { version: app.dataset.version } });
flushSync();
scrollBack?.();
rememberWhenClosed(() => !wizard.isOpen);

startServiceWorker();
startOpening();
open();

async function open() {
  await refresh();
  await tick(); // now the parts of the page are there
  if (scrollBack) await Promise.race([partsAreReady(), wait(1500)]);
  moveAgain();
  if (isOpening()) await Promise.all([partsAreReady(), Promise.race([document.fonts.ready, wait(1500)])]);
  showPage();
  tellIfUpdated(app.dataset.version);
}
