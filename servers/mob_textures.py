"""Gets the pictures of four animals out of Mojang's own Minecraft client, for an easter egg on the console page.

Runs while the dashboard image is built. The pictures belong to Mojang, so they are not in this repo.
Without them the page shows cubes instead of animals, so a failure here never stops a deploy.

    python mob_textures.py <output folder> [<client.jar that is already here>]
"""

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

# Minecraft 1.21.4: the page knows where each part of an animal is in the pictures of this version.
SHA1 = "a7e5a6024bfd3cd614625aa05629adf760020304"
URL = f"https://piston-data.mojang.com/v1/objects/{SHA1}/client.jar"
FILES = {"pig": "pig/pig", "cow": "cow/cow", "chicken": "chicken", "sheep": "sheep/sheep", "wool": "sheep/sheep_fur"}


def main(out: Path, jar: str = "") -> None:
    data = Path(jar).read_bytes() if jar else urllib.request.urlopen(URL, timeout=120).read()
    if hashlib.sha1(data).hexdigest() != SHA1:
        raise ValueError("not the expected Minecraft client")
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name, path in FILES.items():
            (out / f"mob-{name}.png").write_bytes(z.read(f"assets/minecraft/textures/entity/{path}.png"))


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]), *sys.argv[2:3])
        print("animals: ok")
    except Exception as e:
        print(f"animals: skipped ({e!r})")
