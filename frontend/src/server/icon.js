/** The icon of a server: a drawn one, or your own picture. The list opens in a bubble at the button. */
import { openBubble } from "../lib/bubble.svelte.js";
import { pickPicture, smallerPicture } from "../lib/pictures.js";
import { sendChange } from "../lib/servers.svelte.js";
import IconPicker from "./IconPicker.svelte";

const PAGE_PIXELS = 128;
/** In the server list of Minecraft. */
const GAME_PIXELS = 64;

/** Gives {icon}, or {image, game} for your own picture. Gives nothing when you close the bubble. */
export async function chooseIcon(button, picked) {
  const icon = await openBubble(button, IconPicker, { picked });
  if (icon === undefined) return null;
  if (icon !== "own") return { icon };
  const file = await pickPicture();
  const how = { isSquare: true, type: "image/png" };
  return {
    image: await smallerPicture(file, { size: PAGE_PIXELS, ...how }),
    game: await smallerPicture(file, { size: GAME_PIXELS, ...how }),
  };
}

export const sendPicture = (id, picture) => sendChange(id, picture, "PUT", "/pic/icon");

export async function pickIcon(server, button, message) {
  try {
    const choice = await chooseIcon(button, server.icon || "");
    if (choice) await (choice.image ? sendPicture(server.id, choice) : sendChange(server.id, choice));
  } catch (error) {
    message.error(error.message);
  }
}
