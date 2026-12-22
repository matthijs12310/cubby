"""Cubby: a password-protected dashboard for Minecraft servers and a Windows VPS on your own Modal account.

`cubby` is the web app (small, CPU, stops when idle). It starts the other functions; their code is in servers/.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import threading
import time
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent
VERSION = "0.14.0"  # shown under the name in the dashboard; keep pyproject.toml the same


def _setting(name: str, default: str) -> str:
    """Deploy-time setting. Inside containers the value baked into the image (MCG_<name>) wins,
    because Modal sets some MODAL_* variables itself (MODAL_REGION is the container's own region)."""
    return os.environ.get(f"MCG_{name}") or os.environ.get(name) or default


APP_NAME = _setting("MODAL_APP_NAME", "modal-cloud-gaming")
SECRET_NAME = _setting("MODAL_SECRET_NAME", "cloud-gaming-auth")
DICT_NAME = _setting("MODAL_DICT_NAME", "cloud-gaming-state")
REGION = _setting("MODAL_REGION", "eu")
# Minecraft worlds, plugins and backups (one folder per server).
SERVERS_VOLUME_NAME = _setting("MODAL_SERVERS_VOLUME", "cubby-servers")
NOVNC_VERSION = "v1.7.0"
# Settings chosen at deploy time, baked into the images so the containers use the same values.
DEPLOY_ENV = {
    f"MCG_{k}": v
    for k, v in {
        "MODAL_APP_NAME": APP_NAME,
        "MODAL_SECRET_NAME": SECRET_NAME,
        "MODAL_DICT_NAME": DICT_NAME,
        "MODAL_REGION": REGION,
        "MODAL_SERVERS_VOLUME": SERVERS_VOLUME_NAME,
    }.items()
}

SESSION_COOKIE = "mcg_session"
SESSION_MAX_AGE = 7 * 24 * 3600
RATE_WINDOW_S = 300
RATE_MAX_FAILS = 6

app = modal.App(APP_NAME)
state_dict = modal.Dict.from_name(DICT_NAME, create_if_missing=True)
auth_secret = modal.Secret.from_name(SECRET_NAME)


def _volume_exists(name: str) -> bool:
    try:
        modal.Volume.from_name(name).hydrate()
        return True
    except modal.exception.NotFoundError:
        return False


if modal.is_local():
    # Before December 2026 the volume had another name. Renaming it keeps the files.
    if SERVERS_VOLUME_NAME == "cubby-servers" and not _volume_exists("cubby-servers") and _volume_exists("cloud-gaming-servers"):
        modal.Volume.rename("cloud-gaming-servers", "cubby-servers")
    modal.Volume.objects.create(SERVERS_VOLUME_NAME, version=2, allow_existing=True)
servers_volume = modal.Volume.from_name(SERVERS_VOLUME_NAME, create_if_missing=True)
# Region for Minecraft / Windows sandboxes (None = anywhere).
SERVERS_REGION = None if REGION.strip().lower() in ("", "any", "auto") else REGION
# Web traffic goes through the Modal region closest to the servers. Modal only accepts this on the first
# deploy of a function, so the region is part of the function name.
ROUTING_REGION = next((v for k, v in {"eu": "eu-west", "uk": "eu-west", "us-west": "us-west", "ap": "ap-south"}.items()
                       if (SERVERS_REGION or "").lower().startswith(k)), "us-east")
WEB_NAME = f"cubby-{ROUTING_REGION}"

dash_image = (
    modal.Image.debian_slim()
    .apt_install("curl", "ca-certificates")
    # noVNC browser client for the Windows VPS viewer (served behind the dashboard login).
    .run_commands(
        f"curl -fsSL https://github.com/novnc/noVNC/archive/refs/tags/{NOVNC_VERSION}.tar.gz | tar xz -C /opt"
        " && mv /opt/noVNC-* /opt/novnc"
    )
    .pip_install("fastapi", "uvicorn[standard]", "httpx")
    .env(DEPLOY_ENV)
    # Pictures of animals for an easter egg, from Mojang's own Minecraft client. Not in this repo.
    .add_local_file(str(ROOT / "servers" / "mob_textures.py"), "/opt/mob_textures.py", copy=True)
    .run_commands("python /opt/mob_textures.py /opt/web")
    .add_local_dir(str(ROOT / "web"), "/opt/web", copy=True)
    .add_local_python_source("servers", copy=True)
)

# Minecraft server sandboxes: Java 17/21/25 (the supervisor picks one per Minecraft version).
# No local files here, so the dashboard can start sandboxes from the image built at deploy time.
mc_image = (
    modal.Image.debian_slim()
    .apt_install("curl", "ca-certificates", "unzip")
    .run_commands(
        "for v in 8 11 17 21 25; do mkdir -p /opt/java/$v && curl -fsSL"
        " https://api.adoptium.net/v3/binary/latest/$v/ga/linux/x64/jre/hotspot/normal/eclipse"
        " | tar xz -C /opt/java/$v --strip-components=1; done && /opt/java/21/bin/java -version"
    )
)

mc_fn_image = mc_image.env(DEPLOY_ENV).add_local_python_source("servers", copy=True)

win_image = modal.Image.debian_slim().env(DEPLOY_ENV).add_local_python_source("servers", copy=True)


@app.function(image=win_image, cpu=0.125, memory=256, timeout=24 * 3600)
def win_session(size: str = "s", idle_min: int = 15, max_hours: int = 8, keep_disk: bool = True,
                fast_resume: bool = False) -> dict:
    """Runs one Windows VPS session: boots the sandbox, watches idle time, saves the disk on stop."""
    from servers import windows

    return windows.run_session(state_dict, modal.current_function_call_id(), size, float(idle_min),
                               float(max_hours), keep_disk, SERVERS_REGION, fast_resume)


@app.function(
    image=mc_fn_image, cpu=(0.5, 2), memory=4096, timeout=8 * 3600, region=SERVERS_REGION,
    volumes={"/data": servers_volume}, single_use_containers=True,
)
def mc_server(sid: str, run_id: str) -> str:
    """One running Minecraft server (cheap type). The dashboard sets CPU, RAM and timeout per start."""
    from servers import mc_host

    return mc_host.run_server(state_dict, servers_volume, sid, run_id)


@app.function(image=mc_fn_image, cpu=(1, 8), memory=5120, timeout=900, region=SERVERS_REGION, volumes={"/data": servers_volume})
def mc_fast(kind: str, version: str) -> int:
    """Once per Minecraft version: the files for a fast start. Takes about a minute."""
    from servers import mc_host

    servers_volume.reload()
    code = mc_host.make_fast(kind, version)
    servers_volume.commit()
    return code


@app.function(image=win_image, cpu=0.125, memory=128, timeout=300, schedule=modal.Period(days=1))
def keep_settings() -> int:
    """Modal deletes a Dict entry that nobody reads for 7 days: your list of servers. So this reads them once a day."""
    keys = list(state_dict.keys())
    for k in keys:
        state_dict.get(k)
    return len(keys)


@app.function(image=mc_fn_image, cpu=1, memory=1024, timeout=1800, volumes={"/data": servers_volume})
def mc_tool(sid: str, name: str, action: str) -> dict:
    """Backup or restore the world of a stopped Minecraft server on the servers Volume, or a short playit.gg run."""
    import shutil
    import zipfile

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", sid):
        return {"ok": False, "error": "bad server id"}
    if action == "playit":
        from servers import playit

        key = ((state_dict.get("mc_servers") or {}).get(sid) or {}).get("playit_secret")
        return playit.say_hello(key, lambda: state_dict.get(f"mc_playit_hello:{sid}")) if key else {"ok": False}
    servers_volume.reload()  # a warm container still sees the files of its previous call
    srv = Path("/data/servers") / sid
    worlds = ("world", "world_nether", "world_the_end")
    bdir = srv / "backups"
    if action == "backup":
        if not any((srv / w).exists() for w in worlds):
            return {"ok": False, "error": "No world yet. Start the server once first."}
        bdir.mkdir(parents=True, exist_ok=True)
        out = bdir / (time.strftime("%Y-%m-%d_%H-%M-%S") + "_manual.zip")
        tmp = out.with_name(out.name + ".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            files = [f for w in worlds for f in (srv / w).rglob("*") if f.is_file() and f.name != "session.lock"]
            total = sum(f.stat().st_size for f in files) or 1
            done, told = 0, 0.0
            for f in files:
                z.write(f, f.relative_to(srv))
                done += f.stat().st_size
                if time.time() - told > 1:  # for the progress bar on the page
                    told = time.time()
                    state_dict[f"mc_backup_at:{sid}"] = {"call_id": modal.current_function_call_id(),
                                                         "percent": max(1, min(95, int(95 * done / total)))}
        tmp.replace(out)
        servers_volume.commit()
        return {"ok": True, "name": out.name}
    if action == "import":  # name = "<upload id>:<number of parts>"
        from servers import mc_import

        if not re.fullmatch(r"[0-9a-f]{16}:[0-9]{1,5}", name):
            return {"ok": False, "error": "bad upload id"}
        uid, _, count = name.partition(":")
        kind = ((state_dict.get("mc_servers") or {}).get(sid) or {}).get("kind") or "paper"
        res = mc_import.run(srv, uid, int(count), servers_volume.reload, split=kind in ("paper", "purpur", "folia"))
        servers_volume.commit()
        return res
    if action == "restore":
        src = bdir / name
        if "/" in name or not src.is_file():
            return {"ok": False, "error": "Backup not found"}
        with zipfile.ZipFile(src) as z:
            names = z.namelist()
            if not names or any(n.startswith("/") or ".." in n.split("/") or n.split("/")[0] not in worlds
                                for n in names):
                return {"ok": False, "error": "This zip is not a world backup"}
            for w in worlds:
                shutil.rmtree(srv / w, ignore_errors=True)
            z.extractall(srv)
        servers_volume.commit()
        return {"ok": True}
    return {"ok": False, "error": "unknown action"}


@app.function(
    name=WEB_NAME,
    image=dash_image,
    cpu=0.25,
    memory=256,
    scaledown_window=300,  # opening Cubby again within 5 minutes is quick. Costs less than $0.002 each time
    secrets=[auth_secret],
    region=SERVERS_REGION,
    routing_region=ROUTING_REGION,
)
@modal.concurrent(max_inputs=100)  # one container answers all requests of the page at once, or each one starts its own
@modal.asgi_app(label="cubby" if APP_NAME == "modal-cloud-gaming" else f"{APP_NAME}-cubby")
def cubby():
    from fastapi import FastAPI, Request
    from fastapi.middleware.gzip import GZipMiddleware
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

    web_dir = Path("/opt/web")
    # A page asks for its files with "?v=<hash>". The browser keeps them until a deploy changes them.
    versions = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()[:12] for f in web_dir.iterdir() if f.is_file()}

    # Color themes: background (for the browser's own bar) and light or dark. The colors are in web/themes.css.
    # A friends page can have "cubby": green, also when this Cubby has another theme.
    themes = {"": ("#161716", "dark"), "cubby": ("#161716", "dark"), "ocean": ("#0b1a20", "dark"), "ember": ("#1c1614", "dark"), "berry": ("#1a1420", "dark"),
              "light": ("#eef1ee", "light"), "sky": ("#e9eff8", "light")}
    theme_now = {"id": "", "at": -1e9}

    async def _theme() -> str:
        """The theme of this Cubby. Only the first page waits for it, later it is read again behind the page."""
        async def read():
            try:
                found = await state_dict.get.aio("theme", "")
                theme_now.update(id=found if found in themes else "")
            except Exception:
                pass  # the green one, or what it was

        first, old = theme_now["at"] < 0, time.monotonic() - theme_now["at"] > 15
        if old:
            theme_now["at"] = time.monotonic()
        if first:
            await read()
        elif old:
            theme_now["task"] = asyncio.create_task(read())
        return theme_now["id"]

    async def _page(name: str, headers: dict | None = None, theme: str | None = None):
        """`theme`: None is the theme of this Cubby. The page comes with its colors, so it never flashes."""
        html = (web_dir / name).read_text(encoding="utf-8").replace("{{VERSION}}", VERSION)
        theme = theme if theme in themes else await _theme()
        if theme and theme != "cubby":
            bg, scheme = themes[theme]
            html = html.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1)
            html = re.sub(r'(<meta name="theme-color" content=)"[^"]*"', rf'\1"{bg}"', html, count=1)
            html = html.replace('<meta name="color-scheme" content="dark">', f'<meta name="color-scheme" content="{scheme}">', 1)
        html = re.sub(r'"/static/([\w.-]+)"', lambda m: f'"/static/{m[1]}?v={versions.get(m[1], "0")}"', html)
        return HTMLResponse(html, headers=headers)

    def _asset(name: str, media: str, req: Request):
        keep = req.query_params.get("v") == versions.get(name, "")
        return FileResponse(web_dir / name, media_type=media,
                            headers={"Cache-Control": "private, max-age=31536000, immutable"} if keep else None)
    dash_salt_hex = os.environ.get("DASH_PASS_SALT", "").strip()
    dash_hash_hex = os.environ.get("DASH_PASS_HASH", "").strip()
    session_secret = os.environ.get("SESSION_SECRET", "").strip().encode("utf-8")

    fail_log: dict[str, list[float]] = {}
    fail_lock = threading.Lock()

    fastapi_app = FastAPI()

    class Small:
        """Sends text compressed: a third of the size. Your own files and pictures go as they are."""

        def __init__(self, inner):
            self.plain, self.gzip = inner, GZipMiddleware(inner, minimum_size=1000, compresslevel=6)

        async def __call__(self, scope, receive, send):
            path = scope.get("path", "")
            text = scope["type"] == "http" and (path.endswith((".js", ".css", ".svg", ".md")) or not re.search(
                r"^/api/files/download|/backups/|/pic/|\.\w+$", path))
            await (self.gzip if text else self.plain)(scope, receive, send)

    @fastapi_app.middleware("http")
    async def _security_headers(req: Request, call_next):
        resp = await call_next(req)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "SAMEORIGIN" if req.url.path.startswith(("/win/", "/novnc/")) else "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if req.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        else:
            # Pages always come new. They name the version of every file, so old and new never mix.
            resp.headers.setdefault("Cache-Control", "no-cache")
        return resp

    def _client_ip(req: Request) -> str:
        fwd = req.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
        return req.client.host if req.client else "unknown"

    def _is_rate_limited(ip: str) -> bool:
        now = time.monotonic()
        with fail_lock:
            hits = [t for t in fail_log.get(ip, []) if now - t < RATE_WINDOW_S]
            fail_log[ip] = hits
            return len(hits) >= RATE_MAX_FAILS

    def _record_failure(ip: str) -> None:
        now = time.monotonic()
        with fail_lock:
            hits = [t for t in fail_log.get(ip, []) if now - t < RATE_WINDOW_S]
            hits.append(now)
            fail_log[ip] = hits

    def _clear_failures(ip: str) -> None:
        with fail_lock:
            fail_log.pop(ip, None)

    def _verify_password(candidate: str) -> bool:
        if not (dash_salt_hex and dash_hash_hex and candidate):
            return False
        try:
            salt = bytes.fromhex(dash_salt_hex)
            expected = bytes.fromhex(dash_hash_hex)
            derived = hashlib.scrypt(
                candidate.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected)
            )
            return hmac.compare_digest(derived, expected)
        except Exception:
            return False

    def _make_cookie_val() -> str:
        payload = json.dumps({"exp": int(time.time()) + SESSION_MAX_AGE}, separators=(",", ":")).encode("utf-8")
        p_b64 = base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")
        sig = hmac.new(session_secret, p_b64.encode("ascii"), hashlib.sha256).digest()
        s_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode("ascii")
        return f"{p_b64}.{s_b64}"

    def _is_authed(req: Request) -> bool:
        if not session_secret:
            return False
        raw = req.cookies.get(SESSION_COOKIE, "")
        if "." not in raw:
            return False
        p_b64, s_b64 = raw.split(".", 1)
        expected = hmac.new(session_secret, p_b64.encode("ascii"), hashlib.sha256).digest()
        exp_b64 = base64.urlsafe_b64encode(expected).rstrip(b"=").decode("ascii")
        if not hmac.compare_digest(s_b64, exp_b64):
            return False
        try:
            pad = "=" * (-len(p_b64) % 4)
            data = json.loads(base64.urlsafe_b64decode(p_b64 + pad).decode("utf-8"))
            return int(data.get("exp", 0)) > int(time.time())
        except Exception:
            return False

    # --- Minecraft servers & Windows VPS (servers/routes.py) ---
    from servers import routes as server_routes

    friends_look = server_routes.register(
        fastapi_app, is_authed=_is_authed, state_dict=state_dict, volume=servers_volume, mc_image=mc_image,
        region=SERVERS_REGION, win_session_fn=win_session, mc_server_fn=mc_server,
        mc_restore_fn=mc_tool, mc_fast_fn=mc_fast,
    )
    novnc_dir = Path("/opt/novnc").resolve()

    @fastapi_app.get("/win/view")
    async def win_view_page(req: Request):
        if not _is_authed(req):
            return RedirectResponse("/login", status_code=302)
        return await _page("win-view.html")

    @fastapi_app.get("/novnc/{path:path}")
    async def novnc_file(path: str, req: Request):
        if not _is_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        f = (novnc_dir / path).resolve()
        if novnc_dir not in f.parents or not f.is_file() or f.suffix not in (".js", ".css", ".svg", ".png"):
            return JSONResponse({"ok": False, "error": "not found"}, status_code=404)
        media = {".js": "text/javascript; charset=utf-8", ".css": "text/css", ".svg": "image/svg+xml",
                 ".png": "image/png"}[f.suffix]
        return FileResponse(f, media_type=media)

    # --- Public routes ---
    @fastapi_app.get("/join")
    @fastapi_app.get("/join/{token:path}")
    async def join_page(token: str = ""):
        """Friends page of a Minecraft server. The page itself holds nothing private, and tells it when a link is wrong."""
        look = await friends_look(token)
        page = await _page("wake.html", {"X-Robots-Tag": "noindex, nofollow"}, look.get("theme"))
        if look.get("bg"):  # in the page itself, so the picture is there from the start
            page = HTMLResponse(page.body.decode().replace(
                '<main class="solo look"', f'<main class="solo look photo" style="--photo:url(/api/join/{token}/pic/bg?v={look["bg"]})"', 1),
                headers={"X-Robots-Tag": "noindex, nofollow"})
        return page

    @fastapi_app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @fastapi_app.get("/login")
    async def login_page(req: Request):
        if _is_authed(req):
            return RedirectResponse("/", status_code=302)
        return await _page("login.html")

    @fastapi_app.post("/api/login")
    async def api_login(req: Request):
        ip = _client_ip(req)
        if _is_rate_limited(ip):
            return JSONResponse({"ok": False, "error": "Too many attempts"}, status_code=429)
        try:
            body = await req.json()
        except Exception:
            body = {}
        pw = str(body.get("password") or "")
        if not _verify_password(pw):
            _record_failure(ip)
            return JSONResponse({"ok": False, "error": "Invalid passphrase"}, status_code=401)
        _clear_failures(ip)
        resp = JSONResponse({"ok": True})
        resp.set_cookie(
            key=SESSION_COOKIE,
            value=_make_cookie_val(),
            max_age=SESSION_MAX_AGE,
            httponly=True,
            secure=True,
            samesite="lax",
            path="/",
        )
        return resp

    @fastapi_app.post("/api/logout")
    async def api_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(key=SESSION_COOKIE, path="/")
        return resp

    @fastapi_app.post("/api/theme")
    async def api_theme(req: Request):
        if not _is_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        try:
            theme = (await req.json()).get("theme")
        except Exception:
            theme = None
        if theme not in themes or theme == "cubby":
            return JSONResponse({"ok": False, "error": "Unknown theme"}, status_code=400)
        await state_dict.put.aio("theme", theme)
        theme_now.update(id=theme, at=time.monotonic())
        return {"ok": True}

    @fastapi_app.get("/static/{name}")
    async def static_file(name: str, req: Request):
        public_assets = {
            "style.css": "text/css; charset=utf-8",
            "themes.css": "text/css; charset=utf-8",
            "app.webmanifest": "application/manifest+json",
            "cubby.svg": "image/svg+xml",
            "cube.js": "text/javascript; charset=utf-8",
            "icons.js": "text/javascript; charset=utf-8",
            "icon-192.png": "image/png",
            "icon-512.png": "image/png",
        }
        protected_assets = {
            "app.js": "text/javascript; charset=utf-8",
            "servers.js": "text/javascript; charset=utf-8",
            "eggs.js": "text/javascript; charset=utf-8",
            "guides.js": "text/javascript; charset=utf-8",
            "guides.md": "text/plain; charset=utf-8",
            **{f"mob-{m}.png": "image/png" for m in ("pig", "cow", "chicken", "sheep", "wool")},
        }
        if name in public_assets:
            return _asset(name, public_assets[name], req)
        if name in protected_assets:
            if not _is_authed(req):
                return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
            if not (web_dir / name).is_file():  # the animals are left out when their download failed
                return JSONResponse({"ok": False, "error": "not found"}, status_code=404)
            return _asset(name, protected_assets[name], req)
        return JSONResponse({"ok": False, "error": "not found"}, status_code=404)

    @fastapi_app.get("/sw.js")
    async def service_worker():
        """Keeps the page in the browser, so it opens at once. Must be at the top, or it may not answer for "/"."""
        return FileResponse(web_dir / "sw.js", media_type="text/javascript; charset=utf-8")

    # --- Protected UI routes ---
    @fastapi_app.get("/")
    @fastapi_app.get("/modal")
    @fastapi_app.get("/modal/")
    async def modal_page(req: Request):
        if not _is_authed(req):
            return RedirectResponse("/login", status_code=302)
        return await _page("index.html")

    fastapi_app.add_middleware(Small)
    return fastapi_app
