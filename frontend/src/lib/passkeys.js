/** Passkeys: log in with your face, finger or PIN (dashboard/passkeys.py). The login page uses them too, see web/login.html. */
import { api } from "./api.js";

export const canUsePasskeys = !!window.PublicKeyCredential && !!navigator.credentials;

const toBytes = (text) =>
  Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (letter) => letter.charCodeAt(0));
const toText = (buffer) =>
  btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=/g, "");

export const loadPasskeys = async () => (await api("GET", "/api/passkeys")).passkeys;
export const deletePasskey = (id) => api("DELETE", `/api/passkeys/${id}`);
export const logOutOthers = () => api("POST", "/api/logout/others");

/** Gives false when you close the question of your device. */
export async function addPasskey(passphrase) {
  const start = await api("POST", "/api/passkeys/start", { password: passphrase });
  let made;
  try {
    made = await navigator.credentials.create({
      publicKey: {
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
      },
    });
  } catch (error) {
    if (error.name === "InvalidStateError") throw new Error("This device has a passkey already");
    if (error.name === "NotAllowedError") return false;
    throw new Error("This device can't make a passkey");
  }
  await api("POST", "/api/passkeys", {
    challenge: start.challenge,
    credential: {
      id: made.id,
      rawId: made.id,
      type: made.type,
      response: {
        clientDataJSON: toText(made.response.clientDataJSON),
        attestationObject: toText(made.response.attestationObject),
      },
    },
  });
  return true;
}
