/** Pictures that you pick: they are made smaller before they are sent. */

/** Opens the file window of the browser. Never answers when you close it without a pick. */
export function pickPicture() {
  return new Promise((done) => {
    const input = Object.assign(document.createElement("input"), { type: "file", accept: "image/*" });
    input.onchange = () => done(input.files[0]);
    input.click();
  });
}

/** A smaller copy, as text (base64).
    `size`: how wide or high it may be. `isSquare`: only the middle of it. `maxBytes`: how big the file may be. */
export async function smallerPicture(
  file,
  { size, isSquare = false, type = "image/jpeg", maxBytes = Infinity },
) {
  const picture = await createImageBitmap(file).catch(() => {
    throw new Error("This browser can't open that picture");
  });
  const shortest = Math.min(picture.width, picture.height);
  const width = isSquare ? shortest : picture.width;
  const height = isSquare ? shortest : picture.height;
  const mostBigger = isSquare ? 9 : 1;

  for (let quality = 0.84; ; size *= 0.8, quality -= 0.08) {
    const scale = Math.min(mostBigger, size / Math.max(width, height));
    const canvas = Object.assign(document.createElement("canvas"), {
      width: Math.round(width * scale),
      height: Math.round(height * scale),
    });
    const pen = canvas.getContext("2d");
    pen.imageSmoothingQuality = "high";
    const left = (picture.width - width) / 2;
    const top = (picture.height - height) / 2;
    pen.drawImage(picture, left, top, width, height, 0, 0, canvas.width, canvas.height);
    const text = canvas.toDataURL(type, quality).split(",")[1];
    const bytes = text.length * 0.75;
    if (bytes < maxBytes || size < 300) return text;
  }
}
