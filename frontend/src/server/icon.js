/** The icon of a server: a drawn one, or your own picture. The list opens in a bubble at the button. */
import { openBubble } from "../lib/bubble.svelte.js";
import { pickPicture, smallerPicture } from "../lib/pictures.js";
import { sendChange } from "../lib/servers.svelte.js";
import IconPicker from "./IconPicker.svelte";

const PAGE_PIXELS = 128;
/** In the server list of Minecraft. */
const GAME_PIXELS = 64;

export async function pickIcon(server, button, message) {
  const icon = await openBubble(button, IconPicker, { picked: server.icon || "" });
  if (icon === undefined) return;
  try {
    if (icon !== "own") return await sendChange(server.id, { icon });
    const file = await pickPicture();
    const how = { isSquare: true, type: "image/png" };
    const image = await smallerPicture(file, { size: PAGE_PIXELS, ...how });
    const game = await smallerPicture(file, { size: GAME_PIXELS, ...how });
    await sendChange(server.id, { image, game }, "PUT", "/pic/icon");
  } catch (error) {
    message.error(error.message);
  }
}
