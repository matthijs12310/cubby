/** The Create button: makes a real server of the choices. It can be tried again after an error. */
import { api } from "../lib/api.js";
import { uploadWorld } from "../lib/upload-world.js";
import { sendPicture } from "../server/icon.js";

export async function createServer(form) {
  const show = (text, part) => (form.progress = { text, part });

  window.cubeForget("make");
  show("Creating", 0.15);
  await form.stopSaving();
  const { id } = await form.makeDraft();
  const url = `/api/mc/servers/${id}`;

  if (form.world === "import" && form.placedFile !== form.worldFile) await placeWorld(form, id, show);

  show("Almost done", 0.92);
  if (form.picture) {
    await sendPicture(id, form.picture);
    form.icon = "own:"; // the server has it now, and the change below leaves it there
    form.picture = null;
  }
  if (form.starter === "railway") await api("POST", `${url}/gate`, { address: form.railwayAddress.trim() });
  else if (form.draft.gate_token) await api("POST", `${url}/gate`, { action: "off" });
  await api("POST", `${url}/wake`, { action: form.starter === "link" ? "on" : "off" });
  await api("PATCH", url, form.toRequest({ isDraft: false }));
}

/** An import is a backup that is put back. */
async function placeWorld(form, id, show) {
  const file = form.worldFile;
  if (form.uploaded?.file !== file) {
    const { name } = await uploadWorld(file, id, {
      onprogress: (percent) => show(`Uploading ${percent}%`, 0.2 + percent / 200),
      onchecking: () => show("Checking the world", 0.72),
    });
    form.uploaded = { file, name };
  }
  show("Placing the world", 0.8);
  await api("POST", `/api/mc/servers/${id}/backups/${encodeURIComponent(form.uploaded.name)}/restore`);
  form.placedFile = file;
}
