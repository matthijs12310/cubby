"""The HTML pages, the files they use, and the color theme."""

import hashlib
import re
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from servers import devbox
from servers.desktops import Saved

from .cubby import Cubby
from .errors import ApiError
from .login import Login
from .routes.body import read_json
from .routes.friends_link import find_by_code

# Background (for the browser's own bar) and light or dark. The other colors are in web/themes.css.
# "" is the green one. A friends page can have "cubby": green, also when this Cubby has another theme.
THEMES = {
    "": ("#161716", "dark"),
    "cubby": ("#161716", "dark"),
    "ocean": ("#0b1a20", "dark"),
    "ember": ("#1c1614", "dark"),
    "berry": ("#1a1420", "dark"),
    "light": ("#eef1ee", "light"),
    "sky": ("#e9eff8", "light"),
}
THEME_SECONDS = 15

FILE_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}
# The login and friends pages use these, so they need no login.
PUBLIC_FILES = {"style.css", "themes.css", "app.webmanifest", "cubby.svg", "cube.js", "icons.js", "icon-192.png", "icon-512.png"}
PRIVATE_FILES = {"dashboard.js", "guides.md",
                 "mob-pig.png", "mob-cow.png", "mob-chicken.png", "mob-sheep.png", "mob-wool.png"}
FOR_EVER = "private, max-age=31536000, immutable"
NOT_IN_SEARCH = {"X-Robots-Tag": "noindex, nofollow"}


class Theme:
    """The color theme of this Cubby. Only the first page waits for it, later it is read again in the background."""

    def __init__(self, cubby: Cubby):
        self.cubby = cubby
        self.name = ""
        self._read_at: float | None = None

    async def current(self) -> str:
        is_first = self._read_at is None
        if is_first or time.monotonic() - self._read_at > THEME_SECONDS:
            self._read_at = time.monotonic()
            if is_first:
                await self._read()
            else:
                self.cubby.in_background(self._read())
        return self.name

    async def _read(self) -> None:
        name = await self.cubby.read("theme", self.name)
        self.name = name if name in THEMES else ""

    async def change(self, name) -> None:
        if name not in THEMES or name == "cubby":
            raise ApiError("Unknown theme")
        await self.cubby.state.put("theme", name)
        self.name = name
        self._read_at = time.monotonic()


def make_router(cubby: Cubby, login: Login, version: str, web_folder: Path, novnc_folder: Path) -> APIRouter:
    router = APIRouter()
    theme = Theme(cubby)
    novnc_folder = novnc_folder.resolve()
    # A page asks for its files with "?v=<mark>". The browser keeps them until a deploy changes them.
    marks = {file.name: hashlib.sha256(file.read_bytes()).hexdigest()[:12] for file in web_folder.iterdir() if file.is_file()}

    async def page(name: str, own_theme: str | None = None) -> str:
        """The page comes with its colors in it, so it never flashes. `own_theme`: a friends page can have its own."""
        html = (web_folder / name).read_text(encoding="utf-8").replace("{{VERSION}}", version)
        colors = own_theme if own_theme in THEMES else await theme.current()
        if colors not in ("", "cubby"):
            background, scheme = THEMES[colors]
            html = html.replace('<html lang="en">', f'<html lang="en" data-theme="{colors}">', 1)
            html = re.sub(r'(<meta name="theme-color" content=)"[^"]*"', rf'\1"{background}"', html, count=1)
            html = html.replace('name="color-scheme" content="dark"', f'name="color-scheme" content="{scheme}"', 1)

        def with_mark(match) -> str:
            return f'"/static/{match[1]}?v={marks.get(match[1], "0")}"'

        return re.sub(r'"/static/([\w.-]+)"', with_mark, html)

    # ---- pages

    @router.get("/")
    @router.get("/modal")
    @router.get("/modal/")
    async def dashboard(request: Request):
        if not login.is_logged_in(request):
            return RedirectResponse("/login", status_code=302)
        return HTMLResponse(await page("index.html"))

    @router.get("/login")
    async def login_page(request: Request):
        if login.is_logged_in(request):
            return RedirectResponse("/", status_code=302)
        return HTMLResponse(await page("login.html"))

    @router.get("/desktops/{desktop_id}/view")
    async def desktop_screen(desktop_id: str, request: Request):
        if not login.is_logged_in(request):
            return RedirectResponse("/login", status_code=302)
        if (await cubby.desktops.one(desktop_id))["system"] == "devbox":
            return await devbox_page(desktop_id, "terminal")
        return HTMLResponse(await page("desktop-view.html"))

    @router.get("/desktops/{desktop_id}/code")
    async def devbox_code(desktop_id: str, request: Request):
        if not login.is_logged_in(request):
            return RedirectResponse("/login", status_code=302)
        return await devbox_page(desktop_id, "code")

    async def devbox_page(desktop_id: str, name: str):
        """To the terminal or VS Code, on the devbox itself. The secret is in the address, so nobody may keep it."""
        state, creds = [await cubby.read(Saved.key(desktop_id, thing)) or {} for thing in ("state", "creds")]
        link = devbox.links(state, creds).get(name)
        headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
        return RedirectResponse(link, status_code=302, headers=headers) if link else HTMLResponse('<body style="background:#121312;color:#a5aca3;font:15px sans-serif">It is off', 409, headers)

    @router.get("/join")
    @router.get("/join/{code:path}")
    async def friends_page(code: str = ""):
        """The page itself holds nothing private, and tells it when a link is wrong."""
        try:
            _, config = await find_by_code(cubby, "wake_token", code)
        except ApiError:
            config = {}
        if config and (new_place := await cubby.moving.moved_to()):
            return RedirectResponse(f"{new_place}/join/{code}", status_code=302, headers={**NOT_IN_SEARCH, "Cache-Control": "no-store"})
        look = config.get("look") or {}
        html = await page("wake.html", look.get("theme"))
        if look.get("bg"):  # in the page itself, so the picture is there from the start
            photo = f"/api/join/{code}/pic/bg?v={look['bg']}"
            html = html.replace('<main class="solo look"', f'<main class="solo look photo" style="--photo:url({photo})"', 1)
        return HTMLResponse(html, headers=NOT_IN_SEARCH)

    # ---- files

    @router.get("/static/{name}")
    async def static_file(name: str, request: Request):
        if name in PRIVATE_FILES:
            await login.must_be_logged_in(request)
        elif name not in PUBLIC_FILES:
            raise ApiError("not found", 404)
        file = web_folder / name
        if not file.is_file():  # the animals are left out when their download failed
            raise ApiError("not found", 404)
        is_this_version = request.query_params.get("v") == marks.get(name, "")
        return FileResponse(file, media_type=FILE_TYPES[file.suffix], headers={"Cache-Control": FOR_EVER} if is_this_version else None)

    @router.get("/sw.js")
    async def service_worker():
        """Keeps the page in the browser, so it opens at once. It must be at the top, or it may not answer for "/"."""
        return FileResponse(web_folder / "sw.js", media_type=FILE_TYPES[".js"])

    @router.get("/novnc/{path:path}")
    async def novnc_file(path: str, request: Request):
        """noVNC shows the screen of a desktop in the browser."""
        await login.must_be_logged_in(request)
        file = (novnc_folder / path).resolve()
        if novnc_folder not in file.parents or not file.is_file() or file.suffix not in (".js", ".css", ".svg", ".png"):
            raise ApiError("not found", 404)
        return FileResponse(file, media_type=FILE_TYPES[file.suffix])

    # ---- small things

    @router.post("/api/theme")
    async def change_theme(request: Request):
        await login.must_be_logged_in(request)
        await theme.change((await read_json(request)).get("theme"))
        return {"ok": True}

    @router.get("/healthz")
    async def is_it_on():
        return {"ok": True}

    return router
