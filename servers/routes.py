"""Dashboard API for the Minecraft server manager and the Windows VPS.

`register(...)` is called from the `dashboard` ASGI function in dash_app.py. All routes need the
dashboard login cookie. Minecraft servers run in Modal Sandboxes (one per server) with a
small supervisor (servers/mc_supervisor.py); their files live on the servers Volume:

  /servers/<id>/            Paper server folder (world, plugins, server.properties, backups/)
  /jars/                    cached Paper jars
  /bin/                     cached tools (playit agent)

Dict keys: "mc_servers" (configs), "mc_run:<id>" (running sandbox), "win*" (see servers/windows.py).
"""

import asyncio
import json
import re
import secrets
import ssl
import tempfile
import time
from pathlib import Path

import modal

from . import windows as win

SUPERVISOR_SRC = (Path(__file__).parent / "mc_supervisor.py").read_text(encoding="utf-8")
PAPER_API = "https://fill.papermc.io/v3/projects/paper"
SANDBOX_CPU_HOUR = 0.142
SANDBOX_GIB_HOUR = 0.024
MC_OVERHEAD_MB = 1024  # JVM non-heap + supervisor
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ +()-]{0,120}$")
MAX_UPLOAD = 64 * 1024 * 1024

# server.properties keys the dashboard may set, with their kind.
PROP_KINDS = {
    "motd": "str", "difficulty": ("peaceful", "easy", "normal", "hard"),
    "gamemode": ("survival", "creative", "adventure", "spectator"),
    "max-players": "int", "view-distance": "int", "simulation-distance": "int",
    "pvp": "bool", "online-mode": "bool", "white-list": "bool", "hardcore": "bool",
    "allow-flight": "bool", "spawn-protection": "int", "level-seed": "str",
}
DEFAULT_PROPS = {"motd": "A Modal Minecraft server", "difficulty": "normal", "gamemode": "survival",
                 "max-players": 10, "view-distance": 10, "pvp": True, "online-mode": True, "white-list": False}


def mc_cost(cfg: dict) -> float:
    mem_gib = (int(cfg.get("ram_mb", 2048)) + MC_OVERHEAD_MB) / 1024
    return round(float(cfg.get("cpu", 2)) * SANDBOX_CPU_HOUR + mem_gib * SANDBOX_GIB_HOUR, 3)


def _clean_props(raw) -> dict:
    out = {}
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        kind = PROP_KINDS.get(k)
        if kind is None or v is None:
            continue
        if kind == "bool":
            out[k] = bool(v) if not isinstance(v, str) else v.lower() in ("1", "true", "on", "yes")
        elif kind == "int":
            try:
                out[k] = max(0, min(1000, int(v)))
            except (TypeError, ValueError):
                continue
        elif kind == "str":
            out[k] = re.sub(r"[\r\n]", " ", str(v))[:120]
        elif str(v) in kind:
            out[k] = str(v)
    return out


def _clean_cfg(body: dict, old: dict | None = None) -> dict:
    cfg = dict(old or {})
    if "name" in body or not old:
        cfg["name"] = (re.sub(r"\s+", " ", str(body.get("name") or "").strip())[:40]) or "Minecraft server"
    if "version" in body or not old:
        v = str(body.get("version") or "latest").strip()
        cfg["version"] = v if v == "latest" or re.fullmatch(r"[0-9][0-9.]{0,15}", v) else "latest"
    if "ram_mb" in body or not old:
        cfg["ram_mb"] = max(1024, min(16384, int(body.get("ram_mb") or 3072) // 512 * 512))
    if "cpu" in body or not old:
        cfg["cpu"] = max(1.0, min(8.0, float(body.get("cpu") or 2)))
    if "idle_min" in body or not old:
        cfg["idle_min"] = max(0, min(240, int(body.get("idle_min") if body.get("idle_min") is not None else 10)))
    if "max_hours" in body or not old:
        cfg["max_hours"] = max(1, min(23, int(body.get("max_hours") or 8)))
    if "address" in body or not old:
        cfg["address"] = "playit" if body.get("address") == "playit" else "modal"
    if "playit_secret" in body:
        s = str(body.get("playit_secret") or "").strip()
        if s != "********":  # the UI shows a mask for a saved secret
            cfg["playit_secret"] = s[:200]
    if "playit_address" in body:
        cfg["playit_address"] = str(body.get("playit_address") or "").strip()[:120]
    if "props" in body or not old:
        props = dict(DEFAULT_PROPS if not old else cfg.get("props") or {})
        props.update(_clean_props(body.get("props")))
        cfg["props"] = props
    return cfg


def _public_cfg(cfg: dict) -> dict:
    out = {k: v for k, v in cfg.items() if k != "playit_secret"}
    out["playit_secret_set"] = bool(cfg.get("playit_secret"))
    out["cost_hour"] = mc_cost(cfg)
    return out


def register(fastapi_app, *, is_authed, state_dict, volume, mc_image, region, win_session_fn, mc_restore_fn):
    import httpx
    from fastapi import Request, WebSocket
    from fastapi.responses import JSONResponse, StreamingResponse

    versions_cache: dict = {"at": 0.0, "list": []}
    mc_lock = asyncio.Lock()

    @fastapi_app.middleware("http")
    async def _check_server_id(req: Request, call_next):
        # Server ids become Volume paths: only allow the ids this dashboard makes.
        parts = req.url.path.split("/")
        if req.url.path.startswith("/api/mc/servers/") and len(parts) > 4 and not ID_RE.fullmatch(parts[4]):
            return JSONResponse({"ok": False, "error": "Bad server id"}, status_code=400)
        return await call_next(req)

    def unauthorized():
        return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)

    def err(msg: str, code: int = 400):
        return JSONResponse({"ok": False, "error": msg}, status_code=code)

    async def _body(req: Request) -> dict:
        try:
            b = await req.json()
            return b if isinstance(b, dict) else {}
        except Exception:
            return {}

    async def _dget(key, default=None):
        try:
            return await state_dict.get.aio(key, default)
        except Exception:
            return default

    async def _servers() -> dict:
        s = await _dget("mc_servers", {})
        return s if isinstance(s, dict) else {}

    # ------------------------------------------------------------------ Minecraft
    async def _run_info(sid: str) -> dict | None:
        r = await _dget(f"mc_run:{sid}")
        return r if isinstance(r, dict) else None

    async def _running(sid: str) -> dict | None:
        """Run record of a server whose sandbox is still alive (stale records are removed)."""
        run = await _run_info(sid)
        if run and await _sandbox_alive(run["sandbox_id"]):
            return run
        if run:
            await state_dict.pop.aio(f"mc_run:{sid}", None)
        return None

    async def _sandbox_alive(sandbox_id: str) -> bool:
        try:
            sb = await modal.Sandbox.from_id.aio(sandbox_id)
            return (await sb.poll.aio()) is None
        except Exception:
            return False

    async def _sup(run: dict, method: str, path: str, body: dict | None = None, timeout: float = 6.0):
        """Call the supervisor API inside the server sandbox."""
        url = f"https://{run['api_host']}{'' if run.get('api_port', 443) == 443 else ':' + str(run['api_port'])}{path}"
        async with httpx.AsyncClient(timeout=timeout) as c:
            r = await c.request(method, url, json=body, headers={"Authorization": f"Bearer {run['token']}"})
        return r

    async def _mc_state(sid: str, cfg: dict) -> dict:
        run = await _run_info(sid)
        base = {"status": "stopped", "step": "Stopped", "players": [], "join": None}
        if not run:
            return base
        try:
            r = await _sup(run, "GET", "/api/state", timeout=4.0)
            if r.status_code == 200:
                s = r.json()
                s["join"] = _join_address(run, cfg)
                s["started_at"] = run.get("started_at")
                return s
        except Exception:
            pass
        if await _sandbox_alive(run["sandbox_id"]):
            # Sandbox is up but the supervisor API isn't answering yet.
            return {**base, "status": "preparing", "step": "Booting container", "join": _join_address(run, cfg),
                    "started_at": run.get("started_at")}
        await state_dict.pop.aio(f"mc_run:{sid}", None)
        return base

    def _join_address(run: dict, cfg: dict) -> dict:
        out = {"modal": None, "playit": None}
        if run.get("join_host"):
            out["modal"] = f"{run['join_host']}:{run['join_port']}"
        if cfg.get("address") == "playit":
            out["playit"] = cfg.get("playit_address") or None
        return out

    @fastapi_app.get("/api/mc/servers")
    async def mc_list(req: Request):
        if not is_authed(req):
            return unauthorized()
        servers = await _servers()
        states = await asyncio.gather(*[_mc_state(sid, cfg) for sid, cfg in servers.items()])
        items = []
        for (sid, cfg), st in zip(servers.items(), states):
            items.append({"id": sid, **_public_cfg(cfg), "state": st})
        items.sort(key=lambda x: x.get("created_at") or 0)
        return {"ok": True, "servers": items, "region": region}

    @fastapi_app.get("/api/mc/versions")
    async def mc_versions(req: Request):
        if not is_authed(req):
            return unauthorized()
        if time.time() - versions_cache["at"] > 600 or not versions_cache["list"]:
            try:
                async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "modal-cloud-gaming"}) as c:
                    d = (await c.get(PAPER_API)).json()
                vs = [v for g in d["versions"].values() for v in g if re.fullmatch(r"[0-9.]+", v)]
                versions_cache.update(at=time.time(), list=vs[:40])
            except Exception as e:
                if not versions_cache["list"]:
                    return err(f"Could not reach PaperMC: {str(e)[:120]}", 502)
        return {"ok": True, "versions": versions_cache["list"]}

    @fastapi_app.post("/api/mc/servers")
    async def mc_create(req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        async with mc_lock:
            servers = await _servers()
            if len(servers) >= 20:
                return err("You can have up to 20 servers.")
            base = re.sub(r"[^a-z0-9]+", "-", str(body.get("name") or "server").lower()).strip("-")[:20] or "server"
            sid = base
            while sid in servers:
                sid = f"{base}-{secrets.token_hex(2)}"
            cfg = _clean_cfg(body)
            cfg["created_at"] = time.time()
            servers[sid] = cfg
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "id": sid, "server": {"id": sid, **_public_cfg(cfg)}}

    @fastapi_app.patch("/api/mc/servers/{sid}")
    async def mc_update(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            servers[sid] = _clean_cfg(body, servers[sid])
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "server": {"id": sid, **_public_cfg(servers[sid])}}

    @fastapi_app.delete("/api/mc/servers/{sid}")
    async def mc_delete(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            if await _running(sid):
                return err("Stop the server first.", 409)
            servers.pop(sid)
            await state_dict.put.aio("mc_servers", servers)
        try:
            await volume.remove_file.aio(f"/servers/{sid}", recursive=True)
        except Exception:
            pass  # never started: no folder
        return {"ok": True}

    @fastapi_app.post("/api/mc/servers/{sid}/start")
    async def mc_start(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        async with mc_lock:
            cfg = (await _servers()).get(sid)
            if not cfg:
                return err("Server not found", 404)
            if await _running(sid):
                return {"ok": True, "already": True}
            if cfg.get("address") == "playit" and not cfg.get("playit_secret"):
                return err("Add your playit.gg secret key in the server settings, or use the Modal address.")
            token = secrets.token_urlsafe(24)
            env = {
                "MC_ID": sid, "MC_TOKEN": token, "MC_VERSION": cfg["version"], "MC_RAM_MB": str(cfg["ram_mb"]),
                "MC_IDLE_MIN": str(cfg["idle_min"]), "MC_PROPS": json.dumps(cfg.get("props") or {}),
                "PYTHONUNBUFFERED": "1",
            }
            if cfg.get("address") == "playit":
                env["PLAYIT_SECRET"] = cfg.get("playit_secret") or ""
            idle = int(cfg["idle_min"])
            try:
                app = await modal.App.lookup.aio(win.state_dict_app_name(), create_if_missing=True)
                sb = await modal.Sandbox.create.aio(
                    "python3", "-c", SUPERVISOR_SRC,
                    app=app, image=mc_image, env=env, volumes={"/data": volume},
                    cpu=float(cfg["cpu"]), memory=int(cfg["ram_mb"]) + MC_OVERHEAD_MB,
                    timeout=int(cfg["max_hours"]) * 3600,
                    # Backstop if the supervisor hangs: Modal stops the sandbox when no tunnel is in use.
                    idle_timeout=idle * 60 + 1200 if idle > 0 else None,
                    region=region or None,
                    encrypted_ports=[8080], unencrypted_ports=[25565],
                )
                tun = await sb.tunnels.aio(timeout=60)
                api_host, api_port = tun[8080].tls_socket
                join_host, join_port = tun[25565].tcp_socket
            except Exception as e:
                return err(f"Could not start the server: {str(e)[:200]}", 502)
            run = {"sandbox_id": sb.object_id, "token": token, "api_host": api_host, "api_port": api_port,
                   "join_host": join_host, "join_port": join_port, "started_at": time.time()}
            await state_dict.put.aio(f"mc_run:{sid}", run)
        return {"ok": True}

    @fastapi_app.post("/api/mc/servers/{sid}/stop")
    async def mc_stop(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        run = await _run_info(sid)
        if not run:
            return {"ok": True}
        if body.get("force"):
            try:
                sb = await modal.Sandbox.from_id.aio(run["sandbox_id"])
                await sb.terminate.aio()
            except Exception:
                pass
            await state_dict.pop.aio(f"mc_run:{sid}", None)
            return {"ok": True}
        try:
            r = await _sup(run, "POST", "/api/stop")
            return JSONResponse(r.json(), status_code=r.status_code)
        except Exception as e:
            if not await _sandbox_alive(run["sandbox_id"]):
                await state_dict.pop.aio(f"mc_run:{sid}", None)
                return {"ok": True}
            return err(f"Server is not answering ({str(e)[:80]}). Use Force stop.", 502)

    async def _sup_route(sid: str, req: Request, method: str, path: str, body: dict | None = None):
        if not is_authed(req):
            return unauthorized()
        run = await _run_info(sid)
        if not run:
            return err("Server is not running", 409)
        try:
            r = await _sup(run, method, path, body)
            return JSONResponse(r.json(), status_code=r.status_code)
        except Exception as e:
            return err(f"Server is not answering: {str(e)[:120]}", 502)

    @fastapi_app.get("/api/mc/servers/{sid}/log")
    async def mc_log(sid: str, req: Request, since: int = 0):
        return await _sup_route(sid, req, "GET", f"/api/log?since={int(since)}")

    @fastapi_app.post("/api/mc/servers/{sid}/cmd")
    async def mc_cmd(sid: str, req: Request):
        return await _sup_route(sid, req, "POST", "/api/cmd", await _body(req))

    @fastapi_app.post("/api/mc/servers/{sid}/backup")
    async def mc_backup(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if await _running(sid):
            return await _sup_route(sid, req, "POST", "/api/backup", {"label": "manual"})
        # Stopped: zip the world in a short function on the Volume.
        if sid not in await _servers():
            return err("Server not found", 404)
        await mc_restore_fn.spawn.aio(sid, "", "backup")
        return {"ok": True, "note": "Backup started"}

    async def _list_dir(path: str):
        try:
            return await volume.listdir.aio(path)
        except Exception:
            return []

    @fastapi_app.get("/api/mc/servers/{sid}/files")
    async def mc_files(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        backups = [{"name": Path(e.path).name, "size": e.size, "mtime": e.mtime}
                   for e in await _list_dir(f"/servers/{sid}/backups") if e.path.endswith(".zip")]
        plugins = [{"name": Path(e.path).name, "size": e.size, "mtime": e.mtime}
                   for e in await _list_dir(f"/servers/{sid}/plugins") if e.path.endswith(".jar")]
        backups.sort(key=lambda x: x["mtime"], reverse=True)
        plugins.sort(key=lambda x: x["name"].lower())
        return {"ok": True, "backups": backups, "plugins": plugins}

    @fastapi_app.get("/api/mc/servers/{sid}/backups/{name}")
    async def mc_backup_download(sid: str, name: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if not FILE_RE.fullmatch(name) or not name.endswith(".zip"):
            return err("Bad file name")

        async def gen():
            async for chunk in volume.read_file.aio(f"/servers/{sid}/backups/{name}"):
                yield chunk

        return StreamingResponse(gen(), media_type="application/zip",
                                 headers={"Content-Disposition": f'attachment; filename="{sid}_{name}"'})

    @fastapi_app.post("/api/mc/servers/{sid}/backups/{name}/restore")
    async def mc_backup_restore(sid: str, name: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if not FILE_RE.fullmatch(name) or not name.endswith(".zip"):
            return err("Bad file name")
        if await _running(sid):
            return err("Stop the server first.", 409)
        res = await mc_restore_fn.remote.aio(sid, name, "restore")
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    @fastapi_app.delete("/api/mc/servers/{sid}/{kind}/{name}")
    async def mc_file_delete(sid: str, kind: str, name: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if kind not in ("backups", "plugins") or not FILE_RE.fullmatch(name):
            return err("Bad file name")
        try:
            await volume.remove_file.aio(f"/servers/{sid}/{kind}/{name}")
        except Exception as e:
            return err(f"Could not delete: {str(e)[:120]}", 404)
        return {"ok": True}

    @fastapi_app.put("/api/mc/servers/{sid}/plugins/{name}")
    async def mc_plugin_upload(sid: str, name: str, req: Request):
        """Raw upload of one .jar (Paper plugin). Applies at the next server start."""
        if not is_authed(req):
            return unauthorized()
        if sid not in await _servers():
            return err("Server not found", 404)
        if not FILE_RE.fullmatch(name) or not name.lower().endswith(".jar"):
            return err("Only .jar plugin files are allowed")
        size = 0
        with tempfile.NamedTemporaryFile(suffix=".jar") as tmp:
            async for chunk in req.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    return err("File is larger than 64 MB", 413)
                tmp.write(chunk)
            tmp.flush()
            with open(tmp.name, "rb") as f:
                if f.read(2) != b"PK":
                    return err("This is not a .jar file")
            async with volume.batch_upload.aio(force=True) as up:
                up.put_file(tmp.name, f"/servers/{sid}/plugins/{name}")
        return {"ok": True, "size": size}

    # ------------------------------------------------------------------ Windows VPS
    async def _win_state() -> dict:
        st = await _dget("win")
        st = st if isinstance(st, dict) else win.default_state()
        if st.get("status") in ("starting", "running", "saving") and st.get("call_id"):
            try:
                fc = modal.FunctionCall.from_id(st["call_id"])
                await fc.get.aio(timeout=0)
                alive = False
            except TimeoutError:
                alive = True
            except Exception:
                alive = False
            if not alive:
                st = {**win.default_state(), "error": st.get("error")}
                await state_dict.put.aio("win", st)
        disk = await _dget("win_disk")
        if isinstance(disk, dict) and disk.get("image_id"):
            st["disk"] = {"saved_at": disk.get("saved_at"), "mem_size": disk.get("mem_size"),
                          "mem_expires": disk.get("mem_expires") if disk.get("mem_id") else None}
        else:
            st["disk"] = None
        st["region"] = region
        st["sizes"] = {k: {**v, "cost_hour": win.size_cost(k)} for k, v in win.SIZES.items()}
        return st

    @fastapi_app.get("/api/win/status")
    async def win_status(req: Request):
        if not is_authed(req):
            return unauthorized()
        return {"ok": True, "state": await _win_state()}

    @fastapi_app.post("/api/win/start")
    async def win_start(req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        st = await _win_state()
        if st["status"] in ("starting", "running", "saving"):
            return {"ok": True, "state": st}
        size = body.get("size") if body.get("size") in win.SIZES else "s"
        idle_min = max(0, min(240, int(body.get("idle_min") if body.get("idle_min") is not None else 15)))
        max_hours = max(1, min(23, int(body.get("max_hours") or 8)))
        keep_disk = body.get("keep_disk", True) is not False
        fast_resume = body.get("fast_resume") is True
        call = await win_session_fn.spawn.aio(size, idle_min, max_hours, keep_disk, fast_resume)
        st = {**win.default_state(), "status": "starting", "step": "Starting", "call_id": call.object_id,
              "size": size, "started_at": time.time()}
        await state_dict.put.aio("win", st)
        return {"ok": True, "state": st}

    @fastapi_app.post("/api/win/stop")
    async def win_stop(req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        st = await _win_state()
        if body.get("force") and st.get("call_id"):
            try:
                await modal.FunctionCall.from_id(st["call_id"]).cancel.aio(terminate_containers=True)
            except Exception:
                pass
            if st.get("sandbox_id"):
                try:
                    sb = await modal.Sandbox.from_id.aio(st["sandbox_id"])
                    await sb.terminate.aio()
                except Exception:
                    pass
            await state_dict.put.aio("win", win.default_state())
            return {"ok": True}
        await state_dict.put.aio("win_cmd", {"action": "stop", "discard": bool(body.get("discard")), "at": time.time()})
        return {"ok": True}

    @fastapi_app.post("/api/win/reset")
    async def win_reset(req: Request):
        """Delete the saved disk: the next start is a clean Windows."""
        if not is_authed(req):
            return unauthorized()
        st = await _win_state()
        if st["status"] != "stopped":
            return err("Stop Windows first.", 409)
        disk = await _dget("win_disk")
        if isinstance(disk, dict):
            for image_id in {disk.get("image_id"), disk.get("mem_base")} - {None, ""}:
                try:
                    await modal.Image.objects.delete.aio(image_id)
                except Exception:
                    pass
        await state_dict.pop.aio("win_disk", None)
        return {"ok": True}

    @fastapi_app.get("/api/win/creds")
    async def win_creds(req: Request):
        if not is_authed(req):
            return unauthorized()
        st = await _win_state()
        creds = await _dget("win_creds") or {}
        rdp = st.get("rdp")
        return {"ok": True, "user": "Administrator", "password": creds.get("admin_pw"),
                "vnc_password": creds.get("vnc_pw"), "rdp": f"{rdp[0]}:{rdp[1]}" if rdp else None}

    @fastapi_app.get("/api/win/rdp-file")
    async def win_rdp_file(req: Request):
        if not is_authed(req):
            return unauthorized()
        st = await _win_state()
        if not st.get("rdp"):
            return err("Windows is not running", 409)
        host, port = st["rdp"]
        text = (f"full address:s:{host}:{port}\r\nusername:s:Administrator\r\nprompt for credentials:i:1\r\n"
                "screen mode id:i:2\r\nsession bpp:i:32\r\nnetworkautodetect:i:1\r\nbandwidthautodetect:i:1\r\n")
        return StreamingResponse(iter([text.encode()]), media_type="application/x-rdp",
                                 headers={"Content-Disposition": 'attachment; filename="modal-windows.rdp"'})

    @fastapi_app.websocket("/api/win/vnc")
    async def win_vnc(ws: WebSocket):
        """WebSocket <-> VNC (over the Modal TLS tunnel) bridge for the noVNC viewer."""
        origin = ws.headers.get("origin", "")
        if not is_authed(ws) or (origin and origin.split("://", 1)[-1] != ws.headers.get("host", "")):
            await ws.close(code=4401)
            return
        st = await _dget("win") or {}
        if not st.get("vnc") or st.get("status") != "running":
            await ws.close(code=4409)
            return
        proto = ws.headers.get("sec-websocket-protocol", "")
        await ws.accept(subprotocol="binary" if "binary" in proto else None)
        host, port = st["vnc"]
        try:
            reader, writer = await asyncio.open_connection(host, port, ssl=ssl.create_default_context(),
                                                           server_hostname=host)
        except Exception:
            await ws.close(code=1011)
            return

        async def beat():
            while True:
                await state_dict.put.aio("win_viewer_at", time.time())
                await asyncio.sleep(20)

        async def up():
            while True:
                msg = await ws.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                data = msg.get("bytes") or (msg.get("text") or "").encode()
                writer.write(data)
                await writer.drain()

        async def down():
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                await ws.send_bytes(data)

        tasks = [asyncio.create_task(t()) for t in (beat, up, down)]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in tasks:
                t.cancel()
            writer.close()
            try:
                await ws.close()
            except Exception:
                pass
