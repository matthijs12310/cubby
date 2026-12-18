"""Modal Cloud Gaming — fast-deploy dashboard & background GPU builder.

Deploys in ~10 seconds:
  1. `dashboard` — password-protected CPU web app (@modal.asgi_app)
  2. `build_gpu` — one-shot CPU function that builds/deploys `gpu_app.py` in Modal's cloud

`cloud-gaming-builder` secret (Modal token) is mounted ONLY on `build_gpu`, never on
`dashboard` or `gpu_host`.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent

APP_NAME = os.environ.get("MODAL_APP_NAME", "modal-cloud-gaming")
GPU_APP_NAME = os.environ.get("MODAL_GPU_APP_NAME", "modal-cloud-gaming-gpu")
SECRET_NAME = os.environ.get("MODAL_SECRET_NAME", "cloud-gaming-auth")
BUILDER_SECRET_NAME = os.environ.get("MODAL_BUILDER_SECRET_NAME", "cloud-gaming-builder")
DICT_NAME = os.environ.get("MODAL_DICT_NAME", "cloud-gaming-state")
MODAL_GPU = os.environ.get("MODAL_GPU", "A10")

SESSION_COOKIE = "mcg_session"
SESSION_MAX_AGE = 7 * 24 * 3600
RATE_WINDOW_S = 300
RATE_MAX_FAILS = 6

app = modal.App(APP_NAME)
state_dict = modal.Dict.from_name(DICT_NAME, create_if_missing=True)
auth_secret = modal.Secret.from_name(SECRET_NAME)
builder_secret = modal.Secret.from_name(BUILDER_SECRET_NAME)

dash_image = (
    modal.Image.debian_slim()
    .pip_install("fastapi", "uvicorn[standard]", "httpx")
    .add_local_dir(str(ROOT / "web"), "/opt/web", copy=True)
)

builder_image = (
    modal.Image.debian_slim()
    .pip_install("modal")
    .add_local_file(str(ROOT / "gpu_app.py"), "/opt/build/gpu_app.py", copy=True)
    .add_local_dir(str(ROOT / "gpu"), "/opt/build/gpu", copy=True)
)


def _default_session() -> dict:
    return {
        "status": "stopped",
        "call_id": None,
        "gpu": MODAL_GPU,
        "region": None,
        "stream_url": None,
        "ws_url": None,
        "stream_token": None,
        "ssh_cmd": None,
        "stream_ready": False,
        "step": "Stopped",
        "error": None,
        "started_at": None,
    }


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text or "")


@app.function(
    image=builder_image,
    cpu=0.5,
    memory=512,
    timeout=1800,
    secrets=[builder_secret],
)
def build_gpu(
    gpu_app_name: str = GPU_APP_NAME,
    gpu: str = MODAL_GPU,
    region: str = "eu",
    volume_name: str = "cloud-gaming-state",
    secret_name: str = SECRET_NAME,
    dict_name: str = DICT_NAME,
):
    call_id = modal.current_function_call_id()
    build_state = {
        "status": "building",
        "call_id": call_id,
        "gpu": gpu,
        "step": "Starting GPU image build (~4-5 min)...",
        "error": None,
        "started_at": time.time(),
    }
    state_dict["build"] = build_state

    env = {
        **os.environ,
        "PYTHONUNBUFFERED": "1",
        "MODAL_GPU_APP_NAME": gpu_app_name,
        "MODAL_GPU": gpu,
        "MODAL_REGION": region,
        "MODAL_VOLUME_NAME": volume_name,
        "MODAL_SECRET_NAME": secret_name,
        "MODAL_DICT_NAME": dict_name,
    }

    proc = subprocess.Popen(
        ["modal", "deploy", "/opt/build/gpu_app.py"],
        cwd="/opt/build",
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    tail: list[str] = []
    last_step = build_state["step"]

    def _set_step(msg: str) -> None:
        nonlocal last_step
        if msg != last_step:
            last_step = msg
            build_state["step"] = msg
            state_dict["build"] = dict(build_state)

    assert proc.stdout is not None
    for raw_line in proc.stdout:
        line = _strip_ansi(raw_line).strip()
        if not line:
            continue
        print(line, flush=True)
        tail.append(line)
        if len(tail) > 25:
            tail.pop(0)
        low = line.lower()
        if "building image" in low:
            _set_step("Building GPU image...")
        elif "apt" in low or "installing" in low:
            _set_step("Installing system packages & dependencies...")
        elif "dxvk" in low or "meson" in low or "ninja" in low:
            _set_step("Compiling headless DXVK...")
        elif "proton" in low:
            _set_step("Installing GE-Proton...")
        elif "saving image" in low:
            _set_step("Saving GPU image...")
        elif "created app" in low or "app deployed" in low:
            _set_step("Finalizing GPU app...")

    rc = proc.wait()
    if rc == 0:
        state_dict["build"] = {
            "status": "ready",
            "call_id": call_id,
            "gpu": gpu,
            "step": "Ready",
            "error": None,
            "finished_at": time.time(),
        }
        return {"ok": True}

    err = "\n".join(tail[-5:])[-260:] or f"modal deploy exited with code {rc}"
    state_dict["build"] = {
        "status": "error",
        "call_id": call_id,
        "gpu": gpu,
        "step": "Build failed",
        "error": err,
        "finished_at": time.time(),
    }
    return {"ok": False, "error": err}


@app.function(
    image=dash_image,
    cpu=0.25,
    memory=256,
    scaledown_window=60,
    secrets=[auth_secret],
)
@modal.asgi_app()
def dashboard():
    import httpx
    from fastapi import FastAPI, Request
    from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

    web_dir = Path("/opt/web")
    dash_salt_hex = os.environ.get("DASH_PASS_SALT", "").strip()
    dash_hash_hex = os.environ.get("DASH_PASS_HASH", "").strip()
    session_secret = os.environ.get("SESSION_SECRET", "").strip().encode("utf-8")

    fail_log: dict[str, list[float]] = {}
    fail_lock = threading.Lock()
    state_lock = threading.Lock()

    fastapi_app = FastAPI()

    @fastapi_app.middleware("http")
    async def _security_headers(req: Request, call_next):
        resp = await call_next(req)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if req.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        else:
            # Revalidate pages and assets so a redeploy never mixes old CSS/JS with new HTML.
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

    def _read_session() -> dict:
        try:
            cur = state_dict.get("session")
            if isinstance(cur, dict):
                out = _default_session()
                out.update(cur)
                return out
        except Exception:
            pass
        return _default_session()

    def _read_build() -> dict | None:
        try:
            b = state_dict.get("build")
            return b if isinstance(b, dict) else None
        except Exception:
            return None

    def _call_is_alive(call_id: str | None) -> bool:
        if not call_id:
            return False
        try:
            fc = modal.FunctionCall.from_id(call_id)
            fc.get(timeout=0)
            return False
        except TimeoutError:
            return True
        except Exception:
            return False

    async def _probe_health(stream_url: str) -> bool:
        if not stream_url:
            return False
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                r = await client.get(f"{stream_url}/healthz")
                return r.status_code == 200
        except Exception:
            return False

    async def _proxy(req: Request, method: str, subpath: str, timeout: float = 12.0):
        if not _is_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        sess = _read_session()
        stream_url = sess.get("stream_url")
        stream_token = sess.get("stream_token")
        if not stream_url or not stream_token:
            return JSONResponse({"ok": False, "error": "Container is not running"}, status_code=503)
        headers = {"Authorization": f"Bearer {stream_token}"}
        body = await req.body() if method == "POST" else None
        if body:
            headers["Content-Type"] = "application/json"
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                r = await client.request(method, f"{stream_url}{subpath}", content=body, headers=headers)
            try:
                data = r.json()
            except Exception:
                data = {"ok": 200 <= r.status_code < 300, "raw": r.text[:400]}
            return JSONResponse(data, status_code=r.status_code)
        except Exception as e:
            return JSONResponse({"ok": False, "error": str(e)[:200]}, status_code=502)

    # --- Public routes ---
    @fastapi_app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @fastapi_app.get("/login")
    async def login_page(req: Request):
        if _is_authed(req):
            return RedirectResponse("/", status_code=302)
        return FileResponse(web_dir / "login.html")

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

    @fastapi_app.get("/static/{name}")
    async def static_file(name: str, req: Request):
        public_assets = {
            "modal.css": "text/css; charset=utf-8",
            "modal.webmanifest": "application/manifest+json",
            "modal-icon-192.png": "image/png",
            "modal-icon-512.png": "image/png",
        }
        protected_assets = {
            "modal.js": "text/javascript; charset=utf-8",
        }
        if name in public_assets:
            return FileResponse(web_dir / name, media_type=public_assets[name])
        if name in protected_assets:
            if not _is_authed(req):
                return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
            return FileResponse(web_dir / name, media_type=protected_assets[name])
        return JSONResponse({"ok": False, "error": "not found"}, status_code=404)

    # --- Protected UI routes ---
    @fastapi_app.get("/")
    @fastapi_app.get("/modal")
    @fastapi_app.get("/modal/")
    async def modal_page(req: Request):
        if not _is_authed(req):
            return RedirectResponse("/login", status_code=302)
        return FileResponse(web_dir / "modal.html")

    # --- Protected lifecycle routes ---
    @fastapi_app.get("/api/modal/status")
    async def api_modal_status(req: Request):
        if not _is_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)

        build = _read_build()
        if build and build.get("status") == "building":
            if _call_is_alive(build.get("call_id")):
                return JSONResponse({
                    **_default_session(),
                    "status": "building",
                    "gpu": build.get("gpu") or MODAL_GPU,
                    "step": build.get("step") or "Building GPU image...",
                    "build": build,
                })
            # Stale building flag whose call already exited.
            build = {**build, "status": "error", "step": "Build interrupted", "error": "Build task exited unexpectedly"}
            state_dict["build"] = build

        if build and build.get("status") == "error":
            return JSONResponse({
                **_default_session(),
                "status": "error",
                "gpu": build.get("gpu") or MODAL_GPU,
                "step": build.get("step") or "Build failed",
                "error": build.get("error") or "GPU image build failed",
                "build": build,
            })

        sess = _read_session()
        sess["build"] = build
        call_id = sess.get("call_id")
        if call_id and sess.get("status") in ("starting", "running"):
            if not _call_is_alive(call_id):
                sess = {**_default_session(), "build": build}
                state_dict["session"] = _default_session()
            elif sess.get("stream_url"):
                ready = await _probe_health(sess["stream_url"])
                sess["stream_ready"] = ready
                if ready and sess.get("status") != "running":
                    sess["status"] = "running"
                    sess["step"] = "Ready"
                    state_dict["session"] = {k: v for k, v in sess.items() if k != "build"}
        return JSONResponse(sess)

    @fastapi_app.post("/api/modal/start")
    async def api_modal_start(req: Request):
        if not _is_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        with state_lock:
            build = _read_build()
            if build and build.get("status") == "building" and _call_is_alive(build.get("call_id")):
                return JSONResponse({"ok": False, "error": "GPU image is still building"}, status_code=409)
            sess = _read_session()
            if sess.get("call_id") and _call_is_alive(sess["call_id"]):
                return JSONResponse({"ok": True, "state": sess}, status_code=202)
            try:
                gpu_fn = modal.Function.from_name(GPU_APP_NAME, "gpu_host")
                call = gpu_fn.spawn()
            except Exception as e:
                return JSONResponse({"ok": False, "error": f"GPU app not ready: {str(e)[:160]}"}, status_code=503)
            sess = {
                **_default_session(),
                "status": "starting",
                "call_id": call.object_id,
                "step": "Launching GPU container...",
                "started_at": time.time(),
            }
            state_dict["session"] = sess
        return JSONResponse({"ok": True, "state": sess}, status_code=202)

    @fastapi_app.post("/api/modal/stop")
    async def api_modal_stop(req: Request):
        if not _is_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        with state_lock:
            sess = _read_session()
            call_id = sess.get("call_id")
            if call_id:
                try:
                    modal.FunctionCall.from_id(call_id).cancel(terminate_containers=True)
                except Exception:
                    pass
            clean = _default_session()
            state_dict["session"] = clean
        return JSONResponse({"ok": True, "state": clean}, status_code=202)

    # --- Protected streamer & Steam proxies ---
    @fastapi_app.get("/api/modal/proxy/time")
    async def proxy_time(req: Request):
        return await _proxy(req, "GET", "/time", timeout=5.0)

    @fastapi_app.get("/api/modal/proxy/status")
    async def proxy_status(req: Request):
        return await _proxy(req, "GET", "/api/status", timeout=8.0)

    @fastapi_app.get("/api/modal/proxy/painter")
    async def proxy_painter_get(req: Request):
        return await _proxy(req, "GET", "/api/painter", timeout=8.0)

    @fastapi_app.post("/api/modal/proxy/painter")
    async def proxy_painter_post(req: Request):
        return await _proxy(req, "POST", "/api/painter", timeout=10.0)

    @fastapi_app.post("/api/modal/proxy/display")
    async def proxy_display(req: Request):
        return await _proxy(req, "POST", "/api/display", timeout=50.0)

    @fastapi_app.get("/api/steam/status")
    async def proxy_steam_status(req: Request):
        return await _proxy(req, "GET", "/api/steam/status", timeout=8.0)

    @fastapi_app.post("/api/steam/switch")
    async def proxy_steam_switch(req: Request):
        return await _proxy(req, "POST", "/api/steam/switch", timeout=15.0)

    @fastapi_app.post("/api/steam/logout")
    async def proxy_steam_logout(req: Request):
        return await _proxy(req, "POST", "/api/steam/logout", timeout=15.0)

    return fastapi_app
