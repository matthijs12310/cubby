/** The faces of players, cut out of their skins. */

const SIZE = 64;
/** Name -> the face as an address for <img>, or "" when there is none. */
const known = new Map();
/** Name -> the promise for it, so it is asked once. */
const asked = new Map();

export const knownFace = (name) => known.get(name) ?? "";

export function faceOf(name) {
  if (!asked.has(name))
    asked.set(
      name,
      load(name)
        .catch(() => "") // no skin
        .then((face) => (known.set(name, face), face)),
    );
  return asked.get(name);
}

async function load(name) {
  const skin = new Image();
  skin.src = `/api/mc/pic/skin/${encodeURIComponent(name)}`;
  await skin.decode();
  const part = skin.width / 8; // the face is one part of eight, also in a sharper skin
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIZE;
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.imageSmoothingEnabled = false;
  const draw = (column) => pen.drawImage(skin, column * part, part, part, part, 0, 0, SIZE, SIZE);

  // Hair, a hat or glasses lie over the face. In some old skins that part is one filled block: Minecraft skips it too.
  draw(5);
  const { data } = pen.getImageData(0, 0, SIZE, SIZE);
  const isFilled = data.every((value, index) => index % 4 !== 3 || value === 255);
  pen.clearRect(0, 0, SIZE, SIZE);
  draw(1);
  if (!isFilled || skin.height === skin.width) draw(5);
  return canvas.toDataURL();
}
