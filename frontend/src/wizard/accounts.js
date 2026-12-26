/** An address of playit.gg in the wizard. It needs a server that exists, so it makes the draft. */
import { api, wait } from "../lib/api.js";
import { data } from "../lib/data.svelte.js";
import { closeTab, openTab, showInTab } from "../lib/other-tab.js";

// ---- playit.gg. The steps are in dashboard/playit_setup.py.

/** Asking again does not change these. */
const FINISHED = ["off", "ready", "bad_key"];
const HAS_KEY = ["pending", "ready", "problem", "bad_key"];

export const isPlayitFinished = ({ playit }) =>
  FINISHED.includes(playit.step) && playit.bedrock_step !== "pending";

/** `action` is "connect", "check" or "cancel". */
async function askPlayit(form, action) {
  const draft = await form.makeDraft();
  const answer = await api("POST", `/api/mc/servers/${draft.id}/playit/${action}`);
  form.playit = answer;
  form.draft = {
    ...form.draft,
    playit_secret_set: HAS_KEY.includes(answer.step),
    playit_address: answer.address || "",
    ...(answer.bedrock_step && { playit_bedrock_address: answer.bedrock_address || "" }),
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
  if (!data.hasPlayit && !form.draft?.playit_secret_set) openTab();
  await playitAction(form, "connect");
  if (form.playit.step === "waiting") showInTab(form.playit.url);
  else closeTab();
}

/** The switch "Bedrock players too": they get an address of their own. */
export async function switchBedrock(form, isOn) {
  form.bedrock = isOn;
  form.playit = { ...form.playit, bedrock_step: isOn ? "pending" : "off", bedrock_problem: "" };
  try {
    const { server } = await api("PATCH", `/api/mc/servers/${form.draft.id}`, { bedrock: isOn });
    form.draft = { ...form.draft, bedrock: server.bedrock };
    await askPlayit(form, isOn ? "connect" : "check");
  } catch (error) {
    form.showError("footer", error.message);
  }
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
          if (HAS_KEY.includes(form.playit.step)) closeTab(); // you approved it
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
