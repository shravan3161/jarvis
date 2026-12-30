// A photo that the owner takes or picks. It is made smaller and written anew, so where it was taken doesn't go along.

const LONGEST_SIDE = 1568;
const QUALITY = .82;
// The small one is for the screen, and is kept with the conversation.
const SMALL_SIDE = 360;
const SMALL_QUALITY = .7;

export async function readPhoto(file) {
  // Returns {data, type, thumb}: what Claude gets, in base64, and the address of a small one
  const picture = await decode(file);
  const large = drawn(picture, LONGEST_SIDE, QUALITY);
  const thumb = drawn(picture, SMALL_SIDE, SMALL_QUALITY);
  picture.close?.();
  return {data: large.slice(large.indexOf(",") + 1), type: "image/jpeg", thumb};
}

function drawn(picture, longestSide, quality) {
  const scale = Math.min(1, longestSide / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(picture.width * scale));
  canvas.height = Math.max(1, Math.round(picture.height * scale));
  const brush = canvas.getContext("2d");
  brush.fillStyle = "#fff";
  brush.fillRect(0, 0, canvas.width, canvas.height);
  brush.drawImage(picture, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", quality);
}

export const asBlock = photo => ({type: "image", source: {type: "base64", media_type: photo.type, data: photo.data}});

async function decode(file) {
  try {
    return await createImageBitmap(file, {imageOrientation: "from-image"});
  } catch {
    // Some browsers read more kinds of pictures in an <img>.
    const address = URL.createObjectURL(file);
    try {
      const picture = new Image();
      picture.src = address;
      await picture.decode();
      return picture;
    } finally {
      URL.revokeObjectURL(address);
    }
  }
}
