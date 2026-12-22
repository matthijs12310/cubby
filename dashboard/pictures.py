"""Pictures of a server: its icon ("icon", and "game" for Minecraft's own server list) and the background of its
friends page ("bg"). A picture has a mark: a short code that changes with the picture."""

import base64
import hashlib
from pathlib import Path

from fastapi.responses import Response

from .errors import ApiError

PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"
MAX_BYTES = {"icon": 100_000, "bg": 900_000, "game": 40_000}
MAX_IN_MEMORY = 40
DRAWN = Path(__file__).parent / "game_icons"  # made by frontend/scripts/make-game-icons.py


def _decode(text, max_bytes: int) -> bytes | None:
    """A PNG or JPEG that the page made smaller. None: not a picture, or too big."""
    try:
        raw = base64.b64decode(str(text or ""), validate=True)
    except ValueError:
        return None
    return raw if len(raw) <= max_bytes and raw.startswith((PNG, JPEG)) else None


class Pictures:
    def __init__(self, cubby):
        self.cubby = cubby
        self._in_memory: dict = {}  # (server id, mark) -> bytes, so not every visitor waits for the Dict

    async def answer(self, server_id: str, config: dict, what: str) -> Response:
        if what == "icon":
            mark = str(config.get("icon") or "").partition("own:")[2]
        elif what == "bg":
            mark = (config.get("look") or {}).get("bg")
        else:
            mark = ""
        picture = mark and (self._in_memory.get((server_id, mark)) or await self.cubby.read(f"mc_pic:{what}:{server_id}"))
        if not isinstance(picture, bytes):
            raise ApiError("not found", 404)
        if len(self._in_memory) > MAX_IN_MEMORY:
            self._in_memory.clear()
        self._in_memory[server_id, mark] = picture
        return Response(
            picture,
            media_type="image/png" if picture.startswith(PNG) else "image/jpeg",
            headers={"Cache-Control": "private, max-age=31536000, immutable"},
        )

    async def save(self, server_id: str, what: str, sent: dict) -> dict:
        """Gives the config of the server with its new picture."""
        picture = _decode(sent.get("image"), MAX_BYTES[what] if what in ("icon", "bg") else 0)
        for_minecraft = _decode(sent.get("game"), MAX_BYTES["game"]) if what == "icon" else None
        if not picture or (what == "icon" and not (for_minecraft or b"").startswith(PNG)):
            raise ApiError("That is not a picture Cubby can use.")
        mark = hashlib.sha256(picture).hexdigest()[:12]
        async with self.cubby.change_server(server_id) as config:
            await self.cubby.state.put(f"mc_pic:{what}:{server_id}", picture)
            if what == "icon":
                await self.cubby.state.put(f"mc_pic:game:{server_id}", for_minecraft)
                config["icon"] = f"own:{mark}"
            else:
                config["look"] = {**(config.get("look") or {}), "bg": mark}
        return config

    async def for_minecraft(self, server_id: str, config: dict) -> str:
        """The icon for Minecraft's server list, as text. "": it has none."""
        name = str(config.get("icon") or "cube")
        if name.startswith("own:"):
            picture = await self.cubby.read(f"mc_pic:game:{server_id}")
        else:
            file = DRAWN / f"{name}.png"
            picture = file.read_bytes() if file.exists() else None
        return base64.b64encode(picture).decode() if isinstance(picture, bytes) else ""

    def forget(self, server_id: str) -> None:
        for key in [key for key in self._in_memory if key[0] == server_id]:
            del self._in_memory[key]
