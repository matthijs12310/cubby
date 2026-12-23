"""Puts the web app together. dash_app.py runs it on Modal."""

import re
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from . import pages, routes
from .cubby import Cubby, ModalParts
from .errors import ApiError
from .login import Login
from .passkeys import Passkeys
from .routes import update

SERVER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")


def create_app(parts: ModalParts, version: str, web_folder: Path, novnc_folder: Path) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)  # strangers do not need the list of all addresses
    cubby = Cubby(parts)
    login = Login(cubby.state)
    passkeys = Passkeys(login, cubby.state)

    @app.exception_handler(ApiError)
    async def show_error(request: Request, error: ApiError):
        return JSONResponse({"ok": False, "error": error.message}, status_code=error.status)

    @app.middleware("http")
    async def add_headers(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        shown_in_our_page = path.startswith(("/desktops/", "/novnc/"))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN" if shown_in_our_page else "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        else:  # pages always come new. They name the version of every file, so old and new never mix.
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.middleware("http")
    async def check_server_id(request: Request, call_next):
        """Server ids become paths on the Volume, so only take ids that we make ourselves."""
        parts = request.url.path.split("/")  # "", "api", "mc", "servers", id
        if request.url.path.startswith("/api/mc/servers/") and len(parts) > 4 and not SERVER_ID.fullmatch(parts[4]):
            return JSONResponse({"ok": False, "error": "Bad server id"}, status_code=400)
        return await call_next(request)

    @app.middleware("http")
    async def refuse_other_sites(request: Request, call_next):
        """Another website may not press a button here. All Cubbies are on modal.run, so for the browser every other page on
        modal.run is the same site, and it sends the login along. Programs send none of these headers: they have no login."""
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            is_ours = origin is None or origin.split("://", 1)[-1] == request.headers.get("host")
            if not is_ours or request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
                return JSONResponse({"ok": False, "error": "Not allowed from another website"}, status_code=403)
        return await call_next(request)

    for subject in routes.PRIVATE:
        app.include_router(subject.make_router(cubby), dependencies=[Depends(login.must_be_logged_in)])
    app.include_router(update.make_router(cubby, version), dependencies=[Depends(login.must_be_logged_in)])
    for subject in routes.PUBLIC:
        app.include_router(subject.make_public_router(cubby))
    app.include_router(routes.desktops.make_screen_router(cubby, login.is_logged_in))
    app.include_router(login.make_router())
    app.include_router(passkeys.make_router())
    app.include_router(pages.make_router(cubby, login, passkeys, version, web_folder, novnc_folder))

    app.add_middleware(CompressText)
    return app


class CompressText:
    """Sends text compressed: a third of the size. Your own files and pictures go as they are."""

    NEVER = re.compile(r"^/api/files/download|/backups/|/pic/|\.\w+$")
    ALWAYS = (".js", ".css", ".svg", ".md")

    def __init__(self, app):
        self.plain = app
        self.compressed = GZipMiddleware(app, minimum_size=1000, compresslevel=6)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        is_text = scope["type"] == "http" and (path.endswith(self.ALWAYS) or not self.NEVER.search(path))
        await (self.compressed if is_text else self.plain)(scope, receive, send)
