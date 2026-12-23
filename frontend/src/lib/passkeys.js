/** Passkeys: log in with your face, finger or PIN (dashboard/passkeys.py). The login page uses them too, see web/login.html.
    An iPhone wants a press for every question of the device, so adding another passkey takes two: `makeSure` and `addPasskey`. */
import { api } from "./api.js";

export const canUsePasskeys = !!window.PublicKeyCredential && !!navigator.credentials;

const toBytes = (text) =>
  Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (letter) => letter.charCodeAt(0));
const toText = (buffer) =>
  btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=/g, "");

/** What the device answered, as text. */
function credentialOf(made, names) {
  const response = {};
  for (const name of names) if (made.response[name]) response[name] = toText(made.response[name]);
  return { id: made.id, rawId: made.id, type: made.type, response };
}

/** Gives null when you close the question of your device. */
async function askDevice(question, problem) {
  try {
    return await question();
  } catch (error) {
    if (error.name === "NotAllowedError") return null;
    if (error.name === "InvalidStateError") throw new Error("This device has a passkey already");
    throw new Error(problem);
  }
}

export const loadPasskeys = async () => (await api("GET", "/api/passkeys")).passkeys;
export const logOutOthers = () => api("POST", "/api/logout/others");

/** Shows that you have one of the passkeys. Gives null when you stop. */
async function makeSure() {
  const start = await api("POST", "/api/passkeys/sure");
  const publicKey = { challenge: toBytes(start.bytes), userVerification: "required" };
  const made = await askDevice(() => navigator.credentials.get({ publicKey }), "This passkey did not work");
  if (!made) return null;
  const names = ["clientDataJSON", "authenticatorData", "signature", "userHandle"];
  return { challenge: start.challenge, credential: credentialOf(made, names) };
}

/** Gives false when you stop. */
export async function deletePasskey(id) {
  const sure = await makeSure();
  if (sure) await api("DELETE", `/api/passkeys/${id}`, sure);
  return !!sure;
}

/** Gives what addPasskey needs, or null when you stop. The first passkey needs the passphrase, the next ones a passkey. */
export async function startAdding(passphrase) {
  const sure = passphrase ? { password: passphrase } : await makeSure();
  return sure && api("POST", "/api/passkeys/start", sure);
}

/** Gives false when you stop. */
export async function addPasskey(start) {
  const publicKey = {
    challenge: toBytes(start.bytes),
    rp: { name: "Cubby" },
    user: { id: toBytes(start.user), name: start.name, displayName: start.name },
    pubKeyCredParams: [-7, -257, -8].map((alg) => ({ type: "public-key", alg })),
    excludeCredentials: start.have.map((id) => ({ type: "public-key", id: toBytes(id) })),
    authenticatorSelection: {
      residentKey: "required",
      requireResidentKey: true,
      userVerification: "required",
    },
  };
  const made = await askDevice(
    () => navigator.credentials.create({ publicKey }),
    "This device can't make a passkey",
  );
  if (!made) return false;
  const isElsewhere = made.authenticatorAttachment === "cross-platform";
  const isPhone = made.response.getTransports?.().includes("hybrid");
  await api("POST", "/api/passkeys", {
    challenge: start.challenge,
    credential: credentialOf(made, ["clientDataJSON", "attestationObject"]),
    elsewhere: isElsewhere ? (isPhone ? "phone" : "key") : "",
  });
  return true;
}
