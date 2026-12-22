/** Connecting playit.gg and Railway in the wizard. Both need a server that exists, so they make the draft. */
import { api, wait } from "../lib/api.js";
import { oldPage } from "../lib/old-page.js";

// ---- playit.gg. The steps are in dashboard/playit_setup.py.

/** Asking again does not change these. */
const FINISHED = ["off", "ready", "bad_key"];
const HAS_KEY = ["pending", "ready", "problem", "bad_key"];

export const isPlayitFinished = (form) => FINISHED.includes(form.playit.step);

/** `action` is "connect", "check", "cancel" or "disconnect". */
async function askPlayit(form, action) {
  const draft = await form.makeDraft();
  const answer = await api("POST", `/api/mc/servers/${draft.id}/playit/${action}`);
  form.playit = answer;
  form.draft = {
    ...form.draft,
    playit_secret_set: HAS_KEY.includes(answer.step),
    playit_address: answer.address || "",
  };
}

/** For the buttons: an error shows in the window. */
export async function playitAction(form, action) {
  try {
    await askPlayit(form, action);
  } catch (error) {
    form.showError("footer", error.message);
  }
}

export async function connectPlayit(form) {
  // Open the tab during the click, or the browser blocks it as a popup.
  const tab = form.draft?.playit_secret_set ? null : window.open("", "_blank");
  await playitAction(form, "connect");
  if (tab && form.playit.step === "waiting") {
    tab.opener = null;
    tab.location = form.playit.url;
  } else tab?.close();
}

export async function disconnectPlayit(form, button) {
  if (await oldPage.ask(button, "Disconnect playit.gg?", "The fixed address is deleted.", "Disconnect"))
    await playitAction(form, "disconnect");
}

/** Asks again and again until playit.gg is ready. Gives a function that stops it. */
export function followPlayit(form) {
  let isStopped = false;
  (async () => {
    if (form.playit.step) await wait(2500);
    while (!isStopped && !isPlayitFinished(form)) {
      let pause = 2500;
      // While you approve it in another tab, playit.gg needs us to keep asking.
      if (!document.hidden || form.playit.step === "waiting") {
        try {
          await askPlayit(form, "check");
          if (form.playit.step === "problem") pause = 8000;
        } catch {
          pause = 5000;
        }
      }
      await wait(pause);
    }
  })();
  return () => (isStopped = true);
}

// ---- Railway

export function openRailway(form) {
  window.open("https://railway.com/login", "_blank", "noopener");
  form.isRailwayOpened = true;
  if (!form.draft?.gate_token) makeRailwayCode(form);
}

/** The commands for Railway have a secret code of this server in them. */
export async function makeRailwayCode(form) {
  form.railwayError = "";
  try {
    const draft = await form.makeDraft();
    const { server } = await api("POST", `/api/mc/servers/${draft.id}/gate`, { action: "on" });
    form.draft = { ...form.draft, ...server };
  } catch (error) {
    form.railwayError = error.message;
  }
}
