"""Dashboard API for the Minecraft server manager and the Windows VPS.

`register(...)` is called from the `dashboard` ASGI function in dash_app.py. All routes need the
dashboard login cookie. A Minecraft server runs in a Modal Function ("flex": cheap, can be moved by
Modal, see servers/mc_host.py) or a Modal Sandbox ("steady": 3x the price, never interrupted), with a
small supervisor (servers/mc_supervisor.py). The files live on the servers Volume:

  /servers/<id>/            server folder (world, plugins or mods, server.properties, backups/)
  /jars/                    cached server jars
  /bin/                     cached tools (playit agent)

Dict keys: "mc_servers" (configs), "mc_run:<id>" (running server), "mc_net:<id>" (its addresses), "win*" (see servers/windows.py).
"""

import asyncio
import base64
import copy
import hashlib
import io
import json
import re
import secrets
import ssl
import tempfile
import time
from urllib.parse import quote
from pathlib import Path

import modal

from . import mc_host, playit, plugins, pricing, software
from . import windows as win

MC_OVERHEAD_MB = 1024  # JVM non-heap + supervisor
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ +()-]{0,120}$")
WAKE_RE = re.compile(r"^[A-Za-z0-9_-]{24}$")
NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")
MAX_UPLOAD = 64 * 1024 * 1024
MAX_FILE = 4 * 1024 ** 3
IMPORT_PART = 8 * 1024 * 1024  # same as in web/servers.js
MAX_IMPORT_PARTS = 1280  # 10 GB

# server.properties keys the dashboard may set, with their kind.
PROP_KINDS = {
    "motd": "str", "difficulty": ("peaceful", "easy", "normal", "hard"),
    "gamemode": ("survival", "creative", "adventure", "spectator"),
    "max-players": "int", "view-distance": "int", "simulation-distance": "int",
    "pvp": "bool", "online-mode": "bool", "white-list": "bool", "hardcore": "bool",
    "allow-flight": "bool", "spawn-protection": "int", "level-seed": "str",
}
DEFAULT_PROPS = {"motd": "A Cubby server", "difficulty": "normal", "gamemode": "survival",
                 "max-players": 10, "view-distance": 10, "pvp": True, "online-mode": True, "white-list": False}


def mc_cost(cfg: dict, region: str | None) -> dict:
    """Price per hour: "low" = quiet (only the reserved CPU), "high" = all of the max CPU in use."""
    rate = pricing.mc_rates(region)[cfg["mode"]]
    mem = (int(cfg["ram_mb"]) + MC_OVERHEAD_MB) / 1024 * rate["gib"]
    return {"low": round(cfg["cpu_min"] * rate["cpu"] + mem, 4), "high": round(cfg["cpu"] * rate["cpu"] + mem, 4)}


def _with_defaults(cfg: dict) -> dict:
    """Servers made before the "flex" type existed get the cheap defaults."""
    cfg = {"mode": "flex", "cpu_min": 0.5, **cfg}
    cfg["cpu"] = float(cfg.get("cpu") or 2)
    cfg["cpu_min"] = min(float(cfg["cpu_min"]), cfg["cpu"])
    return cfg


def _kind(cfg: dict) -> str:
    return cfg.get("kind") or "paper"


ICONS = {"", "sword", "pick", "tree", "castle", "gem", "flame", "crown", "heart", "star", "ghost", "peak", "rocket", "flag"}
LOOKS = {"", "cubby", "ocean", "ember", "berry", "light", "sky"}  # "": the theme of this Cubby


def _clean_look(raw: dict, old: dict) -> dict:
    """The friends page of one server: theme, text and "bg", the mark of the picture behind it."""
    look = dict(old)
    if raw.get("theme") in LOOKS:
        look["theme"] = raw["theme"]
    if "text" in raw:
        look["text"] = re.sub(r"\s+", " ", str(raw["text"] or "")).strip()[:120]
    if raw.get("bg") == "":
        look["bg"] = ""  # a new picture comes in through its own address
    return {k: v for k, v in look.items() if v}


def _picture(text, limit: int) -> bytes | None:
    """A PNG or JPEG that the page made smaller. None: not a picture, or too big."""
    try:
        raw = base64.b64decode(str(text or ""), validate=True)
    except ValueError:
        return None
    return raw if len(raw) <= limit and raw.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")) else None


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
    if not old or ("kind" in body and old.get("draft")):
        cfg["kind"] = body.get("kind") if body.get("kind") in software.KINDS else "paper"
    elif body.get("kind") in software.KINDS and body["kind"] != _kind(old):
        cfg.update(kind=body["kind"], was=old.get("was") or _kind(old))  # the next start makes a backup first
    if "version" in body or not old:
        v = str(body.get("version") or "latest").strip()
        cfg["version"] = v if v == "latest" or re.fullmatch(r"[0-9][0-9.]{0,15}", v) else "latest"
    if "ram_mb" in body or not old:
        cfg["ram_mb"] = max(1024, min(32768, int(body.get("ram_mb") or 3072) // 512 * 512))
    if "cpu" in body or not old:
        cfg["cpu"] = max(1.0, min(16.0, float(body.get("cpu") or 2)))
    if "cpu_min" in body or not old:
        cfg["cpu_min"] = max(0.25, min(8.0, float(body.get("cpu_min") or 0.5)))
    if "mode" in body or not old:
        cfg["mode"] = "steady" if body.get("mode") == "steady" else "flex"
    if "idle_min" in body or not old:
        cfg["idle_min"] = max(0, min(240, int(body.get("idle_min") if body.get("idle_min") is not None else 10)))
    if "max_hours" in body or not old:
        cfg["max_hours"] = max(1, min(23, int(body.get("max_hours") or 8)))
    if "address" in body or not old:
        cfg["address"] = body.get("address") if body.get("address") in ("playit", "minekube") else "modal"
    if body.get("minekube_name"):
        cfg["minekube_name"] = _minekube_name(str(body["minekube_name"]))
    if cfg["address"] == "minekube" and (_kind(cfg) not in software.MINEKUBE or (
            cfg["version"] != "latest" and software.vtuple(cfg["version"]) < software.MINEKUBE_FROM)):
        cfg["address"] = "modal"  # Minekube is a plugin
    if cfg["address"] == "minekube" and not cfg.get("minekube_name"):
        cfg["minekube_name"] = _minekube_name(f"{cfg['name'][:11]}-{secrets.token_hex(2)}")
    if "playit_secret" in body:
        s = str(body.get("playit_secret") or "").strip()[:200]
        if s and s != "********" and s != cfg.get("playit_secret"):  # a key typed in by hand
            _forget_playit(cfg)
            cfg.update(playit_secret=s, address="playit")
    if cfg["address"] == "playit" and not cfg.get("playit_secret"):
        cfg["address"] = "modal"  # only possible after playit is connected
    if "props" in body or not old:
        props = dict(DEFAULT_PROPS if not old else cfg.get("props") or {})
        props.update(_clean_props(body.get("props")))
        cfg["props"] = props
    if body.get("icon") in ICONS:
        cfg["icon"] = body["icon"]
    if isinstance(body.get("look"), dict):
        cfg["look"] = _clean_look(body["look"], cfg.get("look") or {})
    if isinstance(body.get("allow"), list):  # put on the whitelist at the first start
        cfg["allow"] = list(dict.fromkeys(n for n in body["allow"] if isinstance(n, str) and NAME_RE.fullmatch(n)))[:50]
    if "draft" in body:  # still in the "New server" steps; keeps what the page needs to go on
        cfg["draft"] = "playit" if body["draft"] == "playit" else "yes"
        if not body["draft"]:
            del cfg["draft"]
    return _with_defaults(cfg)


def _minekube_name(text: str) -> str:
    """Part of the address. Minekube takes 4 to 16 letters, numbers and dashes. Too short names get an ending."""
    name = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:16].strip("-")
    return name if len(name) >= 4 else f"{name or 'mc'}-{secrets.token_hex(3)}"


def _forget_playit(cfg: dict) -> None:
    for k in ("playit_secret", "playit_address", "playit_tunnel", "playit_problem"):
        cfg.pop(k, None)


def _public_cfg(cfg: dict, region: str | None) -> dict:
    out = {k: v for k, v in cfg.items() if k != "playit_secret"}
    out["playit_secret_set"] = bool(cfg.get("playit_secret"))
    out["kind"] = _kind(cfg)
    out["cost_hour"] = mc_cost(cfg, region)
    return out


class Kept:
    """The Dict, with a copy of what we read in memory. The page asks every few seconds, and Modal's Dict is a trip of
    ~100 ms each time. `seen` gives the copy at once and looks again behind the page. Everything that decides or changes
    something uses `get`, which always asks the Dict."""

    def __init__(self, real):
        self.real, self.copy, self.count, self.asking = real, {}, {}, {}
        self.get, self.put, self.pop = (type("Aio", (), {"aio": staticmethod(f)}) for f in (self._get, self._put, self._pop))

    def _keep(self, key, value) -> None:
        self.count[key] = self.count.get(key, 0) + 1
        if isinstance(value, bytes):
            return  # pictures have a memory of their own
        self.copy[key] = (time.monotonic(), value)
        if len(self.copy) > 300:
            self.copy.pop(next(iter(self.copy)))

    async def _get(self, key, default=None):
        n = self.count.get(key, 0)
        value = await self.real.get.aio(key, None)
        if self.count.get(key, 0) == n:  # not changed here in the meantime
            self._keep(key, copy.deepcopy(value))
        return default if value is None else value

    async def _put(self, key, value, **kw):
        self.count[key] = self.count.get(key, 0) + 1
        self.copy.pop(key, None)
        done = await self.real.put.aio(key, value, **kw)
        if done is not False:
            self._keep(key, copy.deepcopy(value))
        return done

    async def _pop(self, key, default=None):
        self.count[key] = self.count.get(key, 0) + 1
        self.copy.pop(key, None)
        value = await self.real.pop.aio(key, default)
        self._keep(key, None)
        return value

    async def seen(self, key, default=None):
        at, value = self.copy.get(key, (-1e9, None))
        age = time.monotonic() - at
        if age > 60:  # nobody looked for a while: too old to show
            return await self._get(key, default)
        if age > 1 and key not in self.asking:
            self.asking[key] = task = asyncio.create_task(self._get(key))
            task.add_done_callback(lambda t: (self.asking.pop(key, None), t.cancelled() or t.exception()))
        return default if value is None else copy.deepcopy(value)


def register(fastapi_app, *, is_authed, state_dict, volume, mc_image, region, win_session_fn, mc_server_fn,
             mc_restore_fn, mc_fast_fn=None):
    import httpx
    from fastapi import Request, WebSocket
    from fastapi.responses import JSONResponse, Response, StreamingResponse

    state_dict = Kept(state_dict)
    versions_cache: dict = {}  # kind -> (when, versions)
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

    async def _dseen(key, default=None):
        """For showing things: what we know now, at most a few seconds old."""
        try:
            return await state_dict.seen(key, default)
        except Exception:
            return default

    async def _servers(show: bool = False) -> dict:
        s = await (_dseen if show else _dget)("mc_servers", {})
        return {k: _with_defaults(v) for k, v in s.items()} if isinstance(s, dict) else {}

    # ------------------------------------------------------------------ Minecraft
    async def _run_info(sid: str, show: bool = False) -> dict | None:
        r = await (_dseen if show else _dget)(f"mc_run:{sid}")
        if not isinstance(r, dict):
            return None
        if r.get("run_id"):
            net = await (_dseen if show else _dget)(f"mc_net:{sid}")
            if show and not (isinstance(net, dict) and net.get("run_id") == r["run_id"] and net.get("api_host")):
                net = await _dget(f"mc_net:{sid}")  # it is starting: the address can be there any moment
            if isinstance(net, dict) and net.get("run_id") == r["run_id"]:
                r = {**r, **net}
        return r

    async def _forget_run(sid: str) -> None:
        await state_dict.pop.aio(f"mc_run:{sid}", None)
        await state_dict.pop.aio(f"mc_net:{sid}", None)

    async def _running(sid: str) -> dict | None:
        """Run record of a server that is still alive (stale records are removed)."""
        run = await _run_info(sid)
        if run and await _run_alive(run):
            return run
        if run:
            await _forget_run(sid)
        return None

    async def _run_alive(run: dict) -> bool:
        if run.get("run_id"):
            if not run.get("call_id"):
                return time.time() - run["started_at"] < 60  # being started right now
            try:
                await modal.FunctionCall.from_id(run["call_id"]).get.aio(timeout=0)
            except TimeoutError:
                return True
            except Exception:
                pass
            return False
        try:
            sb = await modal.Sandbox.from_id.aio(run["sandbox_id"])
            return (await sb.poll.aio()) is None
        except Exception:
            return False

    async def _sup(run: dict, method: str, path: str, body: dict | None = None, timeout: float = 6.0):
        """Call the supervisor API of a running server."""
        if not run.get("api_host"):
            raise RuntimeError("still waiting for a machine")
        url = f"https://{run['api_host']}{'' if run.get('api_port', 443) == 443 else ':' + str(run['api_port'])}{path}"
        # One client for all calls, so the line to a server stays open and not every question starts with a new handshake.
        if not lines:
            lines.append(httpx.AsyncClient(limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=60)))
        try:
            return await lines[0].request(method, url, json=body, timeout=timeout, headers={"Authorization": f"Bearer {run['token']}"})
        except httpx.RemoteProtocolError:  # the other side closed the old line just now
            if method != "GET":
                raise
            return await lines[0].request(method, url, timeout=timeout, headers={"Authorization": f"Bearer {run['token']}"})

    lines: list = []

    def _make_fast(need: dict) -> None:
        """A server runs a version without fast start files: make them once, for the next start."""
        key = f"mc_fast:{str(need.get('key'))[:100]}"
        if mc_fast_fn is None or key in fast_asked or need.get("kind") not in software.KINDS:
            return
        fast_asked.add(key)

        async def go():
            try:
                if not await state_dict.put.aio(key, time.time(), skip_if_exists=True):
                    if time.time() - float(await _dget(key, 0) or 0) < 86400:
                        return  # being made, or it failed today
                    await state_dict.put.aio(key, time.time())
                await mc_fast_fn.spawn.aio(need["kind"], str(need["version"]))
            except Exception as e:
                print(f"[mc] no fast start files: {e!r}", flush=True)
        task = asyncio.create_task(go())
        claim_tasks.add(task)
        task.add_done_callback(claim_tasks.discard)

    fast_asked: set = set()
    ending: dict = {}  # server -> the token of the run that is stopping

    async def _mc_state(sid: str, cfg: dict) -> dict:
        run = await _run_info(sid, show=True)
        base = {"status": "stopped", "step": "Stopped", "players": [], "join": None}
        if not run:
            return base
        if run.get("interruptions"):
            base["moved"] = {"count": run["interruptions"], "at": run.get("interrupted_at"),
                             "saved": bool(run.get("world_saved")), "now": bool(run.get("interrupting"))}
        if run.get("interrupting"):
            if await _run_alive(run):
                return {**base, "status": "restarting", "step": "Modal is moving this server",
                        "started_at": run.get("started_at")}
            await _forget_run(sid)
            return {**base, "moved": None}
        try:
            r = await _sup(run, "GET", "/api/state", timeout=4.0)
            if r.status_code == 200:
                s = r.json()
                if s.get("status") in ("stopping", "stopped"):
                    ending[sid] = run["token"]
                if s.get("status") == "stopped":  # the container is still closing: Start would do nothing yet
                    s.update(status="stopping", step="Almost done", progress=0.95)
                s["join"] = _join_address(run, cfg)
                if s.get("fast_need"):
                    _make_fast(s["fast_need"])
                if "minekube" in s:  # the name that is really loaded; servers started before this existed don't tell
                    on = s["minekube"] and s["minekube"] == cfg.get("minekube_name")
                    s["join"]["minekube"] = f"{s['minekube']}.play.minekube.net" if on else None
                s["stale"] = _stale(run, cfg, s)
                if s.get("address_problem"):
                    s["join"]["minekube"] = None
                s["started_at"] = run.get("started_at")
                s["moved"] = base.get("moved")
                return s
        except Exception:
            pass
        if await _run_alive(run):
            if ending.get(sid) == run["token"]:  # it does not answer any more, because it closes
                return {**base, "status": "stopping", "step": "Almost done", "progress": 0.95, "started_at": run.get("started_at")}
            # Started, but the supervisor API isn't answering yet.
            step = "Booting container" if run.get("api_host") else "Waiting for a machine"
            return {**base, "status": "preparing", "step": step, "progress": 0.15 if run.get("api_host") else 0.05, "join": _join_address(run, cfg),
                    "started_at": run.get("started_at")}
        await _forget_run(sid)
        return {**base, "moved": None}

    def _stale(run: dict, cfg: dict, s: dict) -> str:
        """Were settings changed that the running server does not use yet? "minecraft": restarting only Minecraft is
        enough. "all": it needs another machine (size, longest run), so a stop and a start."""
        old = _with_defaults(run.get("cfg") or {})

        def game(c: dict) -> dict:  # the whitelist changes at once, and the seed is only for a new world
            p = {**DEFAULT_PROPS, **(c.get("props") or {})}
            return {k: v for k, v in p.items() if k not in ("white-list", "level-seed") and v not in (False, "", None)}

        if _kind(old) != _kind(cfg) or any(old.get(k) != cfg.get(k) for k in ("ram_mb", "cpu", "cpu_min", "mode", "max_hours")):
            return "all"
        small = (any(old.get(k) != cfg.get(k) for k in ("version", "idle_min")) or game(old) != game(cfg)
                 or bool(old.get("gate_token")) != bool(cfg.get("gate_token"))
                 or (cfg.get("address") == "minekube" and not s["join"]["minekube"]))
        # Servers started before restarting existed can only stop and start.
        return ("minecraft" if "minekube" in s else "all") if small else ""

    def _join_address(run: dict, cfg: dict) -> dict:
        out = {"modal": None, "playit": None, "minekube": None}
        if run.get("join_host"):
            out["modal"] = f"{run['join_host']}:{run['join_port']}"
        started = run.get("cfg") or {}  # playit runs only if it was connected before this start
        if started.get("address") == "playit" and started.get("playit_secret") == cfg.get("playit_secret"):
            out["playit"] = cfg.get("playit_address") or None
        if started.get("address") == "minekube" and started.get("minekube_name") == cfg.get("minekube_name"):
            out["minekube"] = f"{cfg['minekube_name']}.play.minekube.net"
        return out

    async def _real_version(st: dict, cfg: dict) -> str:
        now = st.get("version") or cfg["version"]
        return (await _latest(_kind(cfg)) or now) if now == "latest" else now

    async def _latest(kind: str) -> str:
        """The version that "Latest" is now. Never makes the page wait: a new look happens in the background."""
        known = plugins.latest_known(kind)
        if not known["fresh"] and kind not in latest_tasks:
            async def look():
                try:
                    await state_dict.put.aio(f"mc_latest:{kind}", await plugins.latest(kind))
                except Exception:
                    pass  # the download site is not answering: the next page load tries again
            latest_tasks[kind] = task = asyncio.create_task(look())
            task.add_done_callback(lambda _: latest_tasks.pop(kind, None))
        return known["version"] or str(await _dseen(f"mc_latest:{kind}", "") or "")

    latest_tasks: dict = {}

    @fastapi_app.get("/api/mc/servers")
    async def mc_list(req: Request):
        if not is_authed(req):
            return unauthorized()
        servers = await _servers(show=True)
        kinds = sorted({_kind(cfg) for cfg in servers.values()})
        states, newest = await asyncio.gather(asyncio.gather(*[_mc_state(sid, cfg) for sid, cfg in servers.items()]),
                                              asyncio.gather(*[_latest(k) for k in kinds]))
        items = []
        for (sid, cfg), st in zip(servers.items(), states):
            items.append({"id": sid, **_public_cfg(cfg, region), "state": st})
        items.sort(key=lambda x: x.get("created_at") or 0)
        latest = dict(zip(kinds, newest))
        return {"ok": True, "servers": items, "region": region, "latest": latest,
                "pricing": {**pricing.mc_rates(region), "overhead_mb": MC_OVERHEAD_MB}}

    @fastapi_app.get("/api/mc/versions")
    async def mc_versions(req: Request, kind: str = "paper"):
        if not is_authed(req):
            return unauthorized()
        if kind not in software.KINDS:
            return err("Unknown kind")
        try:
            found = await _versions(kind)
            return {"ok": True, "versions": found, "latest": await _latest(kind), "experimental": await _experimental(kind, found)}
        except Exception as e:
            return err(f"The version list can't be loaded: {str(e)[:120]}", 502)

    async def _experimental(kind: str, found: list[str]) -> list[str] | None:
        """Versions without a stable build. None: not known yet, the page asks again. Looked up in the background."""
        saved = await _dseen(f"mc_exp:{kind}") or {}
        known = {*saved.get("exp", []), *saved.get("stable", [])}
        if (time.time() - saved.get("at", 0) > 6 * 3600 or not known.issuperset(found)) and kind not in exp_tasks:
            async def look():
                try:
                    new = await asyncio.to_thread(software.experimental, kind, saved.get("stable", []))
                    await state_dict.put.aio(f"mc_exp:{kind}", {**new, "at": time.time()})
                except Exception:
                    pass  # the download site is not answering: the next look tries again
            exp_tasks[kind] = task = asyncio.create_task(look())
            task.add_done_callback(lambda _: exp_tasks.pop(kind, None))
        return saved.get("exp")

    exp_tasks: dict = {}

    async def _versions(kind: str) -> list[str]:
        at, found = versions_cache.get(kind, (0.0, []))
        if time.time() - at > 600:
            try:
                found = await asyncio.to_thread(software.versions, kind)
                versions_cache[kind] = (time.time(), found)
            except Exception:
                if not found:
                    raise
        return found

    async def _world_version(sid: str) -> str:
        """The Minecraft version that opened this world last. "": it never started."""
        try:
            last = b"".join([x async for x in volume.read_file.aio(f"/servers/{sid}/.mcg_version")]).decode().strip()
        except Exception:
            return ""
        return last if re.fullmatch(r"[0-9.]+", last) else ""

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
            while sid in servers or await _list_dir(f"/servers/{sid}"):  # also not a folder that is still there
                sid = f"{base}-{secrets.token_hex(2)}"
            await _clear_keys(sid, *KEYS)
            cfg = _clean_cfg(body)
            cfg["created_at"] = time.time()
            servers[sid] = cfg
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "id": sid, "server": {"id": sid, **_public_cfg(cfg, region)}}

    @fastapi_app.patch("/api/mc/servers/{sid}")
    async def mc_update(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        now = (await _servers()).get(sid)
        if now and body.get("kind") in software.KINDS and body["kind"] != _kind(now) and not now.get("draft"):
            name = software.KINDS[body["kind"]]["name"]
            try:
                found, world = await asyncio.gather(_versions(body["kind"]), _world_version(sid))
            except Exception as e:
                return err(f"The versions of {name} can't be loaded: {str(e)[:120]}", 502)
            if world and software.vtuple(found[0]) < software.vtuple(world):
                return err(f"{name} is not made for Minecraft {world} yet.")
            if now["version"] not in found:
                body["version"] = "latest"
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            servers[sid] = _clean_cfg(body, servers[sid])
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "server": {"id": sid, **_public_cfg(servers[sid], region)}}

    async def _working(sid: str) -> dict | None:
        """The run of a server that is really on. After an error (or at the very end of Stop) Minecraft is off, but its
        machine stays a moment, so the page can read why. Nothing is lost then: end that machine now."""
        run = await _running(sid)
        if not run:
            return None
        try:
            r = await _sup(run, "GET", "/api/state", timeout=4.0)
            if r.status_code != 200 or r.json().get("status") not in ("error", "stopped"):
                return run
        except Exception:
            return run  # it does not answer: starting, or closing by itself
        await _end_run(sid, run)
        for _ in range(20):
            if not await _run_alive(run):
                break
            await asyncio.sleep(0.5)
        return None

    async def _end_run(sid: str, run: dict) -> None:
        await _forget_run(sid)  # first, so a moved server does not start again
        try:
            if run.get("call_id"):
                await modal.FunctionCall.from_id(run["call_id"]).cancel.aio(terminate_containers=True)
            elif run.get("sandbox_id"):
                await (await modal.Sandbox.from_id.aio(run["sandbox_id"])).terminate.aio()
        except Exception as e:
            print(f"[mc] end {sid}: {e!r}", flush=True)

    async def _clear_files(sid: str, world: bool = False, keep: tuple = ()) -> str:
        """Deletes the folder of a server, or only its world. Gives what is still there after it, "" when all is gone."""
        top = f"/servers/{sid}"
        # .mcg_version: a new world may also be of an older Minecraft version.
        only = ("world", "world_nether", "world_the_end", ".mcg_version")

        async def left() -> list[str]:
            names = [Path(e.path).name for e in await _list_dir(top)]
            return [n for n in names if n not in keep and (not world or n in only)]

        for _ in range(3):
            names = await left()
            if not names:
                break
            await asyncio.gather(*[volume.remove_file.aio(f"{top}/{n}", recursive=True) for n in names], return_exceptions=True)
        else:
            names = await left()
        if not names and not world and not keep:
            try:
                await volume.remove_file.aio(top, recursive=True)
            except Exception:
                pass  # never started: no folder
        return ", ".join(names[:3])

    async def _clear_keys(sid: str, *keys: str) -> None:
        await asyncio.gather(*[state_dict.pop.aio(f"{k}:{sid}", None) for k in keys], return_exceptions=True)

    # All that Cubby keeps about one server, next to its folder and its row in the list.
    KEYS = ("mc_run", "mc_net", "mc_claim", "mc_plugins", "mc_playit_hello", "mc_playit_lock", "mc_backup", "mc_backup_at",
            "mc_pic:icon", "mc_pic:game", "mc_pic:bg")

    @fastapi_app.get("/api/mc/servers/{sid}/reset")
    async def mc_reset_can(sid: str, req: Request):
        """Is there a world, and is there anything else than backups? If not, there is nothing to delete."""
        if not is_authed(req):
            return unauthorized()
        if sid not in await _servers(show=True):
            return err("Server not found", 404)
        names = {Path(e.path).name for e in await _list_dir(f"/servers/{sid}")}
        return {"ok": True, "world": bool(names & {"world", "world_nether", "world_the_end"}), "all": bool(names - {"backups"})}

    @fastapi_app.post("/api/mc/servers/{sid}/reset")
    async def mc_reset(sid: str, req: Request):
        """{"what": "world"}: the next start makes a new world. {"what": "all"}: a new server with the same settings and
        address. The backups stay."""
        if not is_authed(req):
            return unauthorized()
        what = (await _body(req)).get("what")
        if what not in ("world", "all"):
            return err("Bad request")
        async with mc_lock:
            if sid not in await _servers():
                return err("Server not found", 404)
            if await _working(sid):
                return err("Stop the server first.", 409)
            left = await _clear_files(sid, world=what == "world", keep=("backups",))
            if left:
                return err(f"Could not delete: {left}. Try again.", 502)
            if what == "all":
                await _clear_keys(sid, "mc_plugins")
        return {"ok": True}

    @fastapi_app.delete("/api/mc/servers/{sid}")
    async def mc_delete(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            if await _working(sid):
                return err("Stop the server first.", 409)
            left = await _clear_files(sid)
            if left:
                return err(f"Could not delete: {left}. Try again.", 502)
            cfg = servers.pop(sid)
            await state_dict.put.aio("mc_servers", servers)
            await _clear_keys(sid, *KEYS)
            for k in [k for k in pictures if k[0] == sid]:
                pictures.pop(k, None)
            ending.pop(sid, None)
        await _playit_remove_tunnel(cfg)
        return {"ok": True}

    # ---- the Files page: everything on the servers Volume
    def _file_path(raw: str) -> str | None:
        """A path on the Volume without tricks in it. "" is the top. None: not a path we take."""
        parts = [p for p in str(raw or "").split("/") if p]
        bad = any(p in (".", "..") or len(p) > 200 or re.search(r"[\x00-\x1f\\\x7f]", p) for p in parts)
        return None if bad or len(parts) > 40 else "/".join(parts)

    async def _file_busy(path: str) -> str:
        """Why this can't be changed now: a running server has its files open."""
        parts = path.split("/")
        if parts[0] != "servers" or len(parts) < 2:
            return ""
        cfg = (await _servers()).get(parts[1])
        if cfg and await _working(parts[1]):
            return f"Stop {cfg['name']} first."
        return ""

    @fastapi_app.get("/api/files")
    async def files_list(req: Request, path: str = ""):
        if not is_authed(req):
            return unauthorized()
        path = _file_path(path)
        if path is None:
            return err("Bad path")
        try:
            found = await volume.listdir.aio(f"/{path}")
        except Exception:  # a new Cubby has nothing yet
            return {"ok": True, "path": path, "items": []} if not path else err("This folder is gone.", 404)
        items = [{"name": Path(e.path).name, "dir": int(e.type) == 2, "size": e.size, "mtime": e.mtime} for e in found]
        items.sort(key=lambda i: (not i["dir"], i["name"].lower()))
        return {"ok": True, "path": path, "items": items[:2000], "more": max(0, len(items) - 2000)}

    @fastapi_app.get("/api/files/download")
    async def files_download(req: Request, path: str = ""):
        if not is_authed(req):
            return unauthorized()
        path = _file_path(path)
        if not path:
            return err("Bad path")
        chunks = volume.read_file.aio(f"/{path}")
        try:
            first = await anext(chunks, b"")  # so a wrong path gives an error and not an empty file
        except Exception:
            return err("This file is gone.", 404)

        async def gen():
            yield first
            async for chunk in chunks:
                yield chunk

        return StreamingResponse(gen(), media_type="application/octet-stream",
                                 headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(path.split('/')[-1])}"})

    @fastapi_app.put("/api/files")
    async def files_upload(req: Request, path: str = ""):
        """One file, straight to disk and then to the Volume, so a big file does not need much memory."""
        if not is_authed(req):
            return unauthorized()
        path = _file_path(path)
        if not path:
            return err("Bad path")
        if busy := await _file_busy(path):
            return err(busy, 409)
        size = 0
        with tempfile.NamedTemporaryFile() as tmp:
            async for chunk in req.stream():
                size += len(chunk)
                if size > MAX_FILE:
                    return err("File is larger than 4 GB", 413)
                tmp.write(chunk)
            tmp.flush()
            async with volume.batch_upload.aio(force=True) as up:
                up.put_file(tmp.name, f"/{path}")
        return {"ok": True, "size": size}

    @fastapi_app.delete("/api/files")
    async def files_delete(req: Request, path: str = ""):
        if not is_authed(req):
            return unauthorized()
        path = _file_path(path)
        parts = (path or "").split("/")
        if not path or path == "servers":
            return err("This folder has to stay.")
        if parts[0] == "servers" and len(parts) == 2 and parts[1] in await _servers():
            return err("Delete this server in its settings.", 409)
        if busy := await _file_busy(path):
            return err(busy, 409)
        try:
            await volume.remove_file.aio(f"/{path}", recursive=True)
        except Exception as e:
            return err(f"Not deleted: {str(e)[:120]}", 502)
        return {"ok": True}

    # ---- pictures: the icon of a server ("game" is the same one for Minecraft's own server list) and the friends page
    pictures: dict = {}  # (key, mark) -> bytes, so not every visitor waits for the Dict

    async def _picture_answer(sid: str, cfg: dict, what: str):
        mark = str(cfg.get("icon") or "").partition("own:")[2] if what == "icon" else (cfg.get("look") or {}).get("bg")
        if what not in ("icon", "bg") or not mark:
            return err("not found", 404)
        raw = pictures.get((sid, mark)) or await _dget(f"mc_pic:{what}:{sid}")
        if not isinstance(raw, bytes):
            return err("not found", 404)
        if len(pictures) > 40:
            pictures.clear()
        pictures[sid, mark] = raw
        return Response(raw, media_type="image/png" if raw.startswith(b"\x89PNG") else "image/jpeg",
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @fastapi_app.get("/api/mc/servers/{sid}/pic/{what}")
    async def mc_picture(sid: str, what: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        cfg = (await _servers()).get(sid)
        return await _picture_answer(sid, cfg, what) if cfg else err("Server not found", 404)

    @fastapi_app.put("/api/mc/servers/{sid}/pic/{what}")
    async def mc_picture_set(sid: str, what: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        raw = _picture(body.get("image"), {"icon": 100_000, "bg": 900_000}.get(what, 0))
        game = _picture(body.get("game"), 40_000) if what == "icon" else None
        if not raw or (what == "icon" and not (game and game.startswith(b"\x89PNG"))):
            return err("That is not a picture Cubby can use.")
        mark = hashlib.sha256(raw).hexdigest()[:12]
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            await state_dict.put.aio(f"mc_pic:{what}:{sid}", raw)
            if what == "icon":
                await state_dict.put.aio(f"mc_pic:game:{sid}", game)
                servers[sid]["icon"] = f"own:{mark}"
            else:
                servers[sid]["look"] = {**(servers[sid].get("look") or {}), "bg": mark}
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "server": {"id": sid, **_public_cfg(servers[sid], region)}}

    async def _game_icon(sid: str, cfg: dict) -> str:
        """The own picture of a server, for Minecraft's server list. Empty: it has none."""
        raw = await _dget(f"mc_pic:game:{sid}") if str(cfg.get("icon") or "").startswith("own:") else None
        return base64.b64encode(raw).decode() if isinstance(raw, bytes) else ""

    # ---- playit.gg: fixed join address
    async def _playit_save(sid: str, forget: bool = False, **kw) -> dict | None:
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return None
            if forget:
                _forget_playit(servers[sid])
            servers[sid].update(kw)
            await state_dict.put.aio("mc_servers", servers)
            return servers[sid]

    async def _playit_remove_tunnel(cfg: dict) -> None:
        """Only the tunnel that this dashboard made."""
        if cfg.get("playit_secret") and cfg.get("playit_tunnel"):
            try:
                await playit.delete_tunnel(cfg["playit_secret"], cfg["playit_tunnel"])
            except Exception as e:
                print(f"[mc] playit tunnel not deleted: {e!r}", flush=True)

    async def _playit_live(sid: str, secret: str, address: str = "") -> str:
        """Gives a running server the new key (or none), so it does not need a restart.
        Returns "live", "next" (old server code: from the next start) or "" (not running)."""
        run = await _running(sid)
        if not run or not run.get("api_host"):
            return ""
        started = run.get("cfg") or {}
        if (started.get("playit_secret") or "") == secret and (started.get("address") == "playit") == bool(secret):
            return "live"
        try:
            r = await _sup(run, "POST", "/api/playit", {"secret": secret, "address": address})
        except Exception:
            return "next"
        if r.status_code != 200:
            return "next"
        async with mc_lock:  # remember it, so the page shows the playit address
            raw = await _dget(f"mc_run:{sid}")
            if isinstance(raw, dict) and raw.get("token") == run.get("token"):
                raw["cfg"] = {**(raw.get("cfg") or {}), "playit_secret": secret, "address": "playit" if secret else "modal"}
                await state_dict.put.aio(f"mc_run:{sid}", raw)
        return "live"

    async def _playit_check(sid: str, cfg: dict, retry: bool = False) -> dict:
        """One step further: approval -> key -> tunnel -> address. The page calls this until it is done."""
        claim = await _dget(f"mc_claim:{sid}")
        if claim:
            wait = {"step": "waiting", "url": playit.claim_url(claim["code"]), "code": claim["code"]}
            try:
                step = await playit.claim_step(claim["code"])
                if step == "UserRejected":
                    await state_dict.pop.aio(f"mc_claim:{sid}", None)
                    return {"step": "off", "problem": "You did not approve it on playit.gg."}
                if step != "UserAccepted":
                    return wait
                key = await playit.claim_key(claim["code"])
            except playit.PlayitError as e:
                if e.code in ("CodeExpired", "CodeNotFound", "InvalidCode"):
                    await state_dict.pop.aio(f"mc_claim:{sid}", None)
                    return {"step": "off", "problem": "The link is too old. Connect again."}
                return wait
            cfg = await _playit_save(sid, forget=True, playit_secret=key, address="playit") or cfg
            await state_dict.pop.aio(f"mc_claim:{sid}", None)
        key = cfg.get("playit_secret")
        if not key:
            return {"step": "off"}
        try:
            t = await playit.find_tunnel(key)
        except playit.PlayitError as e:
            if e.bad_key:
                return {"step": "bad_key", "problem": "playit.gg does not accept this key any more. Disconnect and connect again."}
            return {"step": "problem", "problem": f"playit.gg answered: {e.code}"}
        if not t["id"] and (retry or not cfg.get("playit_problem")):
            # One maker at a time: the dashboard can run in several containers.
            lock = f"mc_playit_lock:{sid}"
            if not await state_dict.put.aio(lock, time.time(), skip_if_exists=True):
                if time.time() - float(await _dget(lock, 0) or 0) > 60:
                    await state_dict.pop.aio(lock, None)  # left behind by a stopped container
                return {"step": "pending", "problem": ""}
            try:
                tid = await playit.create_tunnel(key, cfg["name"])
                await _playit_save(sid, playit_tunnel=tid, playit_problem="")
                await state_dict.pop.aio(f"mc_playit_hello:{sid}", None)  # the short run can stop
                return {"step": "pending", "problem": ""}
            except playit.PlayitError as e:
                if e.code == "AgentVersionTooOld":  # this agent never ran: run it shortly, without Minecraft
                    hello = f"mc_playit_hello:{sid}"
                    since = float(await _dget(hello, 0) or 0)
                    if not since or retry:
                        since = time.time()
                        await state_dict.put.aio(hello, since)
                        await mc_restore_fn.spawn.aio(sid, "", "playit")
                    if time.time() - since < playit.HELLO_S + 20:
                        await _playit_save(sid, playit_problem="")
                        return {"step": "pending", "problem": ""}
                    await state_dict.pop.aio(hello, None)
                text = playit.CREATE_ERRORS.get(e.code) or f"The tunnel could not be made ({e.code})."
                cfg = await _playit_save(sid, playit_problem=text) or cfg
            finally:
                await state_dict.pop.aio(lock, None)
        if t["address"]:
            if t["address"] != cfg.get("playit_address") or cfg.get("playit_problem"):
                await _playit_save(sid, playit_address=t["address"], playit_problem="")
            live = await _playit_live(sid, key, t["address"])
            return {"step": "ready", "address": t["address"], "problem": t["problem"], "live": live}
        if t["id"]:
            return {"step": "pending", "problem": ""}
        return {"step": "problem", "problem": cfg.get("playit_problem") or "No tunnel yet."}

    claim_tasks: set = set()  # keeps a reference, or Python can drop a running task

    async def _claim_alive(sid: str, code: str) -> None:
        """playit.gg shows "waiting for agent" until someone asks about the claim, again and again. The page does
        that too, but a phone stops a page in the background, exactly while the user is on playit.gg."""
        end = time.time() + 300
        while time.time() < end:
            await asyncio.sleep(2)
            claim = await _dget(f"mc_claim:{sid}")
            if not claim or claim.get("code") != code:
                return
            try:
                if (await playit.claim_step(code)) in ("UserAccepted", "UserRejected"):
                    return  # the next check of the page takes the key
            except playit.PlayitError:
                return
            except Exception:
                pass  # network: ask again

    async def _playit_route(sid: str, req: Request, action: str):
        if not is_authed(req):
            return unauthorized()
        cfg = (await _servers()).get(sid)
        if not cfg:
            return err("Server not found", 404)
        try:
            if action == "connect" and not cfg.get("playit_secret"):
                code = playit.new_code()
                await state_dict.put.aio(f"mc_claim:{sid}", {"code": code, "at": time.time()})
                task = asyncio.create_task(_claim_alive(sid, code))
                claim_tasks.add(task)
                task.add_done_callback(claim_tasks.discard)
            if action == "cancel":
                await state_dict.pop.aio(f"mc_claim:{sid}", None)
            if action == "disconnect":
                await state_dict.pop.aio(f"mc_claim:{sid}", None)
                await state_dict.pop.aio(f"mc_playit_hello:{sid}", None)
                await _playit_remove_tunnel(cfg)
                await _playit_save(sid, forget=True, address="modal")
                await _playit_live(sid, "")
                return {"ok": True, "step": "off"}
            return {"ok": True, **await _playit_check(sid, cfg, retry=action == "connect")}
        except httpx.HTTPError as e:
            return err(f"playit.gg is not answering ({type(e).__name__}). Try again.", 502)

    for _action in ("connect", "check", "cancel", "disconnect"):
        def _make(action: str):
            async def handler(sid: str, req: Request):
                return await _playit_route(sid, req, action)
            return handler
        fastapi_app.post(f"/api/mc/servers/{{sid}}/playit/{_action}")(_make(_action))

    @fastapi_app.post("/api/mc/servers/{sid}/start")
    async def mc_start(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        return await _start_server(sid)

    # ---- friends link: a secret address where anyone can see and start one server, nothing else
    async def _by_token(kind: str, token: str):
        """Server of a friends link ("wake_token") or of a Railway listener ("gate_token")."""
        if WAKE_RE.fullmatch(token):
            for sid, cfg in (await _servers(show=True)).items():
                if cfg.get(kind) and secrets.compare_digest(cfg[kind], token):
                    return sid, cfg
        return None, None

    def _off_in(st: dict) -> int | None:
        """Seconds until the server stops by itself: nobody plays, or the max run time ends."""
        now = st.get("now") or time.time()
        idle = float(st.get("idle_min") or 0) * 60
        ends = [st["deadline"]] if st.get("deadline") else []
        if idle and not st.get("players") and st.get("last_player_at"):
            ends.append(st["last_player_at"] + idle)
        return max(0, round(min(ends) - now)) if ends else None

    async def _wake_view(sid: str, cfg: dict) -> dict:
        st = await _mc_state(sid, cfg)
        join = st.get("join") or {}
        status = {"stopped": "off", "running": "on", "error": "bad"}.get(st["status"], "wait")
        return {"ok": True, "name": cfg["name"], "version": await _real_version(st, cfg), "status": status,
                "icon": cfg.get("icon") or "", "text": (cfg.get("look") or {}).get("text") or "",
                "step": st.get("step") or "", "stopping": st["status"] == "stopping", "progress": st.get("progress"),
                "idle_min": cfg["idle_min"], "off_in": _off_in(st) if status == "on" else None,
                "address": (join.get(cfg["address"]) or join.get("modal"))
                if status == "on" else None,
                "players": st.get("players") or [], "max_players": st.get("max_players"),
                "v": st.get("mark") if status == "on" else None}

    @fastapi_app.get("/api/join/{token}")
    async def wake_state(token: str, since: str = ""):
        """With `since` (the "v" of the last answer) it answers when someone joins or leaves, or after 20 s."""
        sid, cfg = await _by_token("wake_token", token)
        if sid and re.fullmatch(r"[0-9a-f]{16}", since) and (run := await _run_info(sid)):
            try:
                await _sup(run, "GET", f"/api/players?since={since}", timeout=26)
            except Exception:
                pass  # it is stopping: the view below tells it
        return await _wake_view(sid, cfg) if sid else err("not found", 404)

    async def friends_look(token: str) -> dict:
        """The look of the page itself, for dash_app.py."""
        _, cfg = await _by_token("wake_token", token)
        return (cfg or {}).get("look") or {}

    @fastapi_app.get("/api/join/{token}/pic/{what}")
    async def wake_picture(token: str, what: str):
        sid, cfg = await _by_token("wake_token", token)
        return await _picture_answer(sid, cfg, what) if sid else err("not found", 404)

    @fastapi_app.post("/api/join/{token}")
    async def wake_start(token: str):
        sid, cfg = await _by_token("wake_token", token)
        if not sid:
            return err("not found", 404)
        r = await _start_server(sid)
        if not isinstance(r, dict):
            return err("could not start", 502)  # the details are for the owner only
        return await _wake_view(sid, cfg)

    # ---- join to start: the listener on Railway (railway/main.py) asks here
    async def _gate_view(sid: str, cfg: dict) -> dict:
        v = await _wake_view(sid, cfg)
        run = await _run_info(sid) if v["status"] == "on" else None
        # Players can be sent on (since Minecraft 1.20.5) if the server was started with that setting.
        num = [int(x) for x in re.findall(r"\d+", str(v["version"]))]
        transfer = bool(run and (run.get("cfg") or {}).get("gate_token")) and num >= [1, 20, 5]
        return {"ok": True, "name": v["name"], "status": v["status"], "address": v["address"], "transfer": transfer,
                "online": len(v["players"]),
                "max_players": (cfg.get("props") or {}).get("max-players")}

    async def _may_start(sid: str, cfg: dict, player: str) -> bool:
        """The name is what the player's game says. The server itself checks the real account later."""
        who = cfg.get("gate_who") or "anyone"
        if who == "anyone":
            return True
        names = cfg.get("gate_names") or []
        if who == "whitelist":  # operators can always join a server with a whitelist
            lists = await asyncio.gather(_names(sid, "whitelist.json"), _names(sid, "ops.json"))
            names = lists[0] + lists[1]
        return player.lower() in {n.lower() for n in names}

    @fastapi_app.get("/api/gate/{token}")
    async def gate_state(token: str):
        sid, cfg = await _by_token("gate_token", token)
        return await _gate_view(sid, cfg) if sid else err("not found", 404)

    @fastapi_app.post("/api/gate/{token}")
    async def gate_start(token: str, req: Request):
        sid, cfg = await _by_token("gate_token", token)
        if not sid:
            return err("not found", 404)
        player = str((await _body(req)).get("player") or "")
        if not NAME_RE.fullmatch(player) or not await _may_start(sid, cfg, player):
            return err("not allowed", 403)
        if not isinstance(await _start_server(sid), dict):
            return err("could not start", 502)
        print(f"[mc] {sid} started by joining: {player}", flush=True)
        return await _gate_view(sid, cfg)

    @fastapi_app.post("/api/mc/servers/{sid}/gate")
    async def gate_set(sid: str, req: Request):
        """Join to start: on/off, who may start the server, and the Railway address to show."""
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        new: dict = {}
        if "who" in body:
            if body["who"] not in ("anyone", "whitelist", "custom"):
                return err("Bad choice")
            new["gate_who"] = body["who"]
        if "names" in body:
            names = [n for n in re.split(r"[\s,;]+", str(body["names"])[:4000]) if n]
            bad = [n for n in names if not NAME_RE.fullmatch(n)]
            if bad:
                return err(f"This is not a valid player name: {bad[0][:20]}")
            new["gate_names"] = list(dict.fromkeys(names))[:200]
        if "address" in body:
            address = str(body["address"] or "").strip()
            if address and not re.fullmatch(r"[A-Za-z0-9.-]{1,200}(:[0-9]{1,5})?", address):
                return err("This is not a valid address. It looks like name.proxy.rlwy.net:12345")
            new["gate_address"] = address
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            cfg = servers[sid]
            if body.get("action") == "off":
                for k in ("gate_token", "gate_address"):
                    cfg.pop(k, None)
            else:
                cfg.update(new)
                cfg.setdefault("gate_token", secrets.token_urlsafe(18))
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "server": {"id": sid, **_public_cfg(cfg, region)}}

    @fastapi_app.post("/api/mc/servers/{sid}/wake")
    async def wake_set(sid: str, req: Request):
        """Turns the friends link on ("on"), makes a new one ("new") or turns it off ("off")."""
        if not is_authed(req):
            return unauthorized()
        action = (await _body(req)).get("action")
        if action not in ("on", "new", "off"):
            return err("Bad action")
        async with mc_lock:
            servers = await _servers()
            if sid not in servers:
                return err("Server not found", 404)
            cfg = servers[sid]
            if action == "off":
                cfg.pop("wake_token", None)
            elif action == "new" or not cfg.get("wake_token"):
                cfg["wake_token"] = secrets.token_urlsafe(18)
            await state_dict.put.aio("mc_servers", servers)
        return {"ok": True, "wake_token": cfg.get("wake_token")}

    async def _names(sid: str, file: str) -> list[str]:
        """Player names in one of the server's own list files."""
        try:
            raw = b"".join([c async for c in volume.read_file.aio(f"/servers/{sid}/{file}")])
            return [str(e["name"]) for e in json.loads(raw) if e.get("name")]
        except Exception:
            return []

    async def _start_server(sid: str):
        async with mc_lock:
            cfg = (await _servers()).get(sid)
            if not cfg:
                return err("Server not found", 404)
            if await _working(sid):
                return {"ok": True, "already": True}
            if cfg.get("draft"):
                return err("Finish creating this server first.", 409)
            if cfg.get("address") == "playit" and not cfg.get("playit_secret"):
                return err("Connect playit.gg in the server settings, or use the Modal address.")
            run = {"token": secrets.token_urlsafe(24), "started_at": time.time(), "cfg": cfg}
            if icon := await _game_icon(sid, cfg):
                run["icon"] = icon
            # Reserved (always paid), max (extra is paid while used). A higher max does not start faster (measured), and it stays.
            cpu = (cfg["cpu_min"], cfg["cpu"])
            memory = int(cfg["ram_mb"]) + MC_OVERHEAD_MB
            # The supervisor stops the server at max_hours; Modal's own limit is only the backstop.
            timeout = int(cfg["max_hours"]) * 3600 + 900
            try:
                if cfg["mode"] == "flex":
                    run["run_id"] = secrets.token_hex(8)
                    await state_dict.pop.aio(f"mc_net:{sid}", None)
                    await state_dict.put.aio(f"mc_run:{sid}", run)  # the Function reads its settings from here
                    call = await mc_server_fn.with_options(cpu=cpu, memory=memory, timeout=timeout).spawn.aio(
                        sid, run["run_id"])
                    run["call_id"] = call.object_id
                else:
                    idle = int(cfg["idle_min"])
                    app = await modal.App.lookup.aio(win.state_dict_app_name(), create_if_missing=True)
                    sb = await modal.Sandbox.create.aio(
                        "python3", "-c", mc_host.supervisor_packed(),
                        app=app, image=mc_image, env=mc_host.build_env(sid, run), volumes={"/data": volume},
                        cpu=cpu, memory=memory, timeout=timeout,
                        # Backstop if the supervisor hangs: Modal stops the sandbox when no tunnel is in use.
                        idle_timeout=idle * 60 + 1200 if idle > 0 else None,
                        region=region or None,
                        encrypted_ports=[8080], unencrypted_ports=[25565],
                    )
                    tun = await sb.tunnels.aio(timeout=60)
                    run["sandbox_id"] = sb.object_id
                    run["api_host"], run["api_port"] = tun[8080].tls_socket
                    run["join_host"], run["join_port"] = tun[25565].tcp_socket
            except Exception as e:
                await _forget_run(sid)
                return err(f"Could not start the server: {str(e)[:200]}", 502)
            await state_dict.put.aio(f"mc_run:{sid}", run)
        return {"ok": True}

    restarts: dict = {}  # server id -> the task that starts it again; Stop cancels it

    @fastapi_app.post("/api/mc/servers/{sid}/restart")
    async def mc_restart(sid: str, req: Request):
        """Only Minecraft starts again, with the settings of now. Minekube is a plugin, so it needs this."""
        if not is_authed(req):
            return unauthorized()
        cfg = (await _servers()).get(sid)
        run = await _run_info(sid)
        if not cfg or not run:
            return err("The server is not running.", 409)
        env = mc_host.build_env(sid, {**run, "cfg": cfg, "icon": await _game_icon(sid, cfg)})
        if (await _mc_state(sid, cfg)).get("stale") == "all":
            try:
                await _sup(run, "POST", "/api/stop")
            except Exception as e:
                return err(f"Server is not answering: {str(e)[:120]}", 502)

            async def again():
                for _ in range(100):
                    await asyncio.sleep(1.5)
                    if not await _running(sid):
                        await _start_server(sid)
                        return
            old = restarts.pop(sid, None)
            if old:
                old.cancel()
            restarts[sid] = asyncio.create_task(again())
            return {"ok": True}
        try:
            r = await _sup(run, "POST", "/api/restart", {
                "version": env["MC_VERSION"], "idle_min": env["MC_IDLE_MIN"],
                "props": json.loads(env["MC_PROPS"]), "address": env["MC_ADDRESS"],
                "name": env.get("CONNECT_ENDPOINT", ""), "secret": env.get("PLAYIT_SECRET", ""),
                "icon": env["MC_ICON"]})
        except Exception as e:
            return err(f"Server is not answering: {str(e)[:120]}", 502)
        if r.status_code == 200:
            async with mc_lock:  # a server that Modal moves starts with these settings too
                raw = await _dget(f"mc_run:{sid}")
                if isinstance(raw, dict) and raw.get("token") == run.get("token"):
                    keep = {k: cfg.get(k) for k in ("props", "address", "minekube_name", "playit_secret", "playit_address",
                                                    "version", "idle_min", "gate_token")}
                    raw["cfg"] = {**(raw.get("cfg") or {}), **keep}
                    await state_dict.put.aio(f"mc_run:{sid}", raw)
        return JSONResponse(r.json(), status_code=r.status_code)

    @fastapi_app.post("/api/mc/servers/{sid}/stop")
    async def mc_stop(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        task = restarts.pop(sid, None)
        if task:
            task.cancel()
        run = await _run_info(sid)
        if not run:
            return {"ok": True}
        if body.get("force"):
            await _end_run(sid, run)
            return {"ok": True}
        try:
            r = await _sup(run, "POST", "/api/stop")
            if r.status_code == 200:
                ending[sid] = run["token"]
            return JSONResponse(r.json(), status_code=r.status_code)
        except Exception as e:
            if not await _run_alive(run):
                await _forget_run(sid)
                return {"ok": True}
            return err(f"Server is not answering ({str(e)[:80]}). Use Force stop.", 502)

    async def _sup_route(sid: str, req: Request, method: str, path: str, body: dict | None = None, timeout: float = 6.0):
        if not is_authed(req):
            return unauthorized()
        run = await _run_info(sid)
        if not run:
            return err("Server is not running", 409)
        try:
            r = await _sup(run, method, path, body, timeout)
            return JSONResponse(r.json(), status_code=r.status_code)
        except Exception as e:
            return err(f"Server is not answering: {str(e)[:120]}", 502)

    @fastapi_app.get("/api/mc/servers/{sid}/log")
    async def mc_log(sid: str, req: Request, since: int = 0, wait: int = 0):
        """With `wait` it answers when there is a new line, or after 20 s."""
        return await _sup_route(sid, req, "GET", f"/api/log?since={int(since)}{'&wait=1' if wait else ''}", timeout=26 if wait else 6)

    @fastapi_app.post("/api/mc/servers/{sid}/cmd")
    async def mc_cmd(sid: str, req: Request):
        return await _sup_route(sid, req, "POST", "/api/cmd", await _body(req))

    @fastapi_app.post("/api/mc/servers/{sid}/backup")
    async def mc_backup(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if await _working(sid):
            return await _sup_route(sid, req, "POST", "/api/backup", {"label": "manual"})
        # Stopped: zip the world in a short function on the Volume.
        if sid not in await _servers():
            return err("Server not found", 404)
        call = await mc_restore_fn.spawn.aio(sid, "", "backup")
        await state_dict.put.aio(f"mc_backup:{sid}", {"call_id": call.object_id, "percent": 1})
        return {"ok": True, "note": "Backup started"}

    @fastapi_app.get("/api/mc/servers/{sid}/backup")
    async def mc_backup_state(sid: str, req: Request):
        """How far a backup is: {"percent": None} when there is none."""
        if not is_authed(req):
            return unauthorized()
        job = await _dget(f"mc_backup:{sid}")
        if isinstance(job, dict) and job.get("call_id"):  # made by mc_tool, the server was off
            try:
                res = await modal.FunctionCall.from_id(job["call_id"]).get.aio(timeout=0)
            except TimeoutError:
                share = await _dget(f"mc_backup_at:{sid}")
                same = isinstance(share, dict) and share.get("call_id") == job["call_id"]
                return {"ok": True, "percent": share["percent"] if same else 1}
            except Exception as e:
                res = {"ok": False, "error": str(e)[:200] or "The backup failed."}
            await state_dict.pop.aio(f"mc_backup:{sid}", None)
            await state_dict.pop.aio(f"mc_backup_at:{sid}", None)
            return {"ok": True, "percent": None, "error": None if (res or {}).get("ok") else (res or {}).get("error")}
        run = await _run_info(sid)
        if run:
            try:
                s = (await _sup(run, "GET", "/api/state", timeout=4.0)).json()
                n = s.get("backup")
                return {"ok": True, "percent": n if isinstance(n, int) else 1 if n else None, "error": s.get("backup_error")}
            except Exception:
                pass
        return {"ok": True, "percent": None}

    # ---- players
    @fastapi_app.get("/api/mc/servers/{sid}/players")
    async def mc_players(sid: str, req: Request, since: str = ""):
        """With `since` (the "v" of the last answer) it answers when something changed, or after 20 s."""
        if not is_authed(req):
            return unauthorized()
        cfg = (await _servers()).get(sid)
        if not cfg:
            return err("Server not found", 404)
        run = await _run_info(sid)
        if run:
            try:
                r = None
                if since:
                    r = await _sup(run, "GET", f"/api/players?since={quote(since)}", timeout=26)
                if r is None or r.status_code == 404:  # servers started before this existed don't know "since"
                    r = await _sup(run, "GET", "/api/players")
                if r.status_code == 404:
                    return err("Restart the server once to manage players here.", 409)
                return {**r.json(), "live": True}
            except Exception:
                pass  # still booting: show the saved lists
        out = {"ok": True, "live": False, "online": [], "whitelist_on": bool((cfg.get("props") or {}).get("white-list"))}

        out["ops"], out["whitelist"], out["banned"] = await asyncio.gather(
            _names(sid, "ops.json"), _names(sid, "whitelist.json"), _names(sid, "banned-players.json"))
        return out

    @fastapi_app.post("/api/mc/servers/{sid}/players")
    async def mc_player_action(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        body = await _body(req)
        action = str(body.get("action") or "")
        if action in ("whitelist-on", "whitelist-off"):
            # Also a setting, so it stays the same after a restart.
            async with mc_lock:
                servers = await _servers()
                if sid not in servers:
                    return err("Server not found", 404)
                servers[sid] = _clean_cfg({"props": {"white-list": action == "whitelist-on"}}, servers[sid])
                await state_dict.put.aio("mc_servers", servers)
            if not await _run_info(sid):
                return {"ok": True, "text": "Saved"}
        run = await _run_info(sid)
        if not run:
            return err("Start the server first.", 409)
        try:
            r = await _sup(run, "POST", "/api/players", {"action": action, "name": body.get("name")}, timeout=12)
            return JSONResponse(r.json(), status_code=r.status_code)
        except Exception as e:
            return err(f"Server is not answering: {str(e)[:120]}", 502)

    # ---- import a world: the page sends the zip in parts, mc_tool turns it into a normal backup
    UPLOAD_RE = re.compile(r"[0-9a-f]{16}")

    @fastapi_app.put("/api/mc/servers/{sid}/import/{uid}/{part}")
    async def mc_import_part(sid: str, uid: str, part: int, req: Request):
        if not is_authed(req):
            return unauthorized()
        if not UPLOAD_RE.fullmatch(uid) or not 0 <= part < MAX_IMPORT_PARTS:
            return err("Bad upload")
        if sid not in await _servers():
            return err("Server not found", 404)
        data = bytearray()
        async for chunk in req.stream():
            data += chunk
            if len(data) > IMPORT_PART:
                return err("Upload part is too large", 413)
        async with volume.batch_upload.aio(force=True) as up:
            up.put_file(io.BytesIO(bytes(data)), f"/servers/{sid}/import-{uid}/part-{part:05d}")
        return {"ok": True}

    @fastapi_app.post("/api/mc/servers/{sid}/import/{uid}")
    async def mc_import_finish(sid: str, uid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if not UPLOAD_RE.fullmatch(uid) or sid not in await _servers():
            return err("Bad upload")
        parts = (await _body(req)).get("parts")
        if not isinstance(parts, int) or not 1 <= parts <= MAX_IMPORT_PARTS:
            return err("Bad upload")
        call = await mc_restore_fn.spawn.aio(sid, f"{uid}:{parts}", "import")
        return {"ok": True, "call": call.object_id}

    @fastapi_app.get("/api/mc/servers/{sid}/import/{call_id}")
    async def mc_import_status(sid: str, call_id: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        if not re.fullmatch(r"fc-[A-Za-z0-9]{10,40}", call_id):
            return err("Bad upload")
        try:
            res = await modal.FunctionCall.from_id(call_id).get.aio(timeout=0)
        except TimeoutError:
            return {"ok": True, "busy": True}
        except Exception as e:
            return err(f"Import failed: {str(e)[:120]}", 502)
        return JSONResponse(res, status_code=200 if res.get("ok") else 400)

    async def _list_dir(path: str):
        try:
            return await volume.listdir.aio(path)
        except Exception:
            return []

    async def _plugin_dir(sid: str) -> str:
        """Fabric and NeoForge have mods, the others plugins."""
        kind = _kind((await _servers()).get(sid) or {})
        return f"/servers/{sid}/{software.KINDS[kind]['folder'] or 'plugins'}"

    @fastapi_app.get("/api/mc/servers/{sid}/files")
    async def mc_files(sid: str, req: Request):
        if not is_authed(req):
            return unauthorized()
        backups = [{"name": Path(e.path).name, "size": e.size, "mtime": e.mtime}
                   for e in await _list_dir(f"/servers/{sid}/backups") if e.path.endswith(".zip")]
        jars = [{"name": Path(e.path).name, "size": e.size, "mtime": e.mtime}
                for e in await _list_dir(await _plugin_dir(sid))
                if e.path.endswith(".jar") and not Path(e.path).name.startswith("cubby-")]  # ours, on old versions
        known = await _dget(f"mc_plugins:{sid}", {}) or {}
        for j in jars:  # installed with the plugin finder
            j.update({k: known.get(j["name"], {}).get(k) for k in ("id", "title", "version", "slug")})
        backups.sort(key=lambda x: x["mtime"], reverse=True)
        jars.sort(key=lambda x: (x["title"] or x["name"]).lower())
        return {"ok": True, "backups": backups, "plugins": jars}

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
        if await _working(sid):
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
            await volume.remove_file.aio(f"/servers/{sid}/backups/{name}" if kind == "backups" else f"{await _plugin_dir(sid)}/{name}")
        except Exception as e:
            return err(f"Could not delete: {str(e)[:120]}", 404)
        if kind == "plugins":
            await _plugins_note(sid, remove=[name])
        return {"ok": True}

    # ---- plugin finder. "mc_plugins:<id>" keeps which file came from which Modrinth project.
    async def _plugins_note(sid: str, add: dict | None = None, remove: list | None = None) -> None:
        async with mc_lock:
            known = dict(await _dget(f"mc_plugins:{sid}", {}) or {})
            for name in remove or []:
                known.pop(name, None)
            known.update(add or {})
            await state_dict.put.aio(f"mc_plugins:{sid}", known)

    async def _mc_version(sid: str, cfg: dict) -> str:
        """The Minecraft version this server will start with."""
        if cfg["version"] != "latest":
            return cfg["version"]
        latest, last = await asyncio.gather(plugins.latest(_kind(cfg)), _world_version(sid))
        return last if last and software.vtuple(last) > software.vtuple(latest) else latest

    async def _plugin_route(sid: str, req: Request, work):
        if not is_authed(req):
            return unauthorized()
        cfg = (await _servers()).get(sid)
        if not cfg:
            return err("Server not found", 404)
        if not software.KINDS[_kind(cfg)]["loaders"]:
            return err("This kind of server has no plugins.")
        try:
            async with plugins.client() as c:
                return {"ok": True, **await work(c, await _mc_version(sid, cfg), _kind(cfg))}
        except plugins.PluginError as e:
            return err(str(e))
        except httpx.HTTPError as e:
            return err(f"Modrinth is not answering ({type(e).__name__}). Try again.", 502)

    @fastapi_app.get("/api/mc/servers/{sid}/plugins/search")
    async def mc_plugin_search(sid: str, req: Request, q: str = ""):
        async def work(c, mc, kind):
            return {"version": mc, "results": await plugins.search(c, q.strip(), mc, kind)}
        return await _plugin_route(sid, req, work)

    @fastapi_app.get("/api/mc/servers/{sid}/plugins/updates")
    async def mc_plugin_updates(sid: str, req: Request):
        async def work(c, mc, kind):
            known, found = await asyncio.gather(_dget(f"mc_plugins:{sid}", {}), _list_dir(await _plugin_dir(sid)))
            here = {Path(e.path).name for e in found}  # another kind of server has another folder
            known = {n: p for n, p in (known or {}).items() if n in here}

            async def one(name, p):
                v = await plugins.best_version(c, p["id"], mc, kind)
                return {"file": name, "id": p["id"], "title": p["title"], "new": v["version_number"] if v else None,
                        "update": bool(v and v["id"] != p["version_id"])}
            return {"version": mc, "plugins": await asyncio.gather(*[one(n, p) for n, p in list(known.items())[:50]])}
        return await _plugin_route(sid, req, work)

    @fastapi_app.post("/api/mc/servers/{sid}/plugins/install")
    async def mc_plugin_install(sid: str, req: Request):
        """Installs or updates one plugin, with the plugins that it needs."""
        project = str((await _body(req)).get("id") or "")

        async def work(c, mc, kind):
            known = await _dget(f"mc_plugins:{sid}", {}) or {}
            folder = await _plugin_dir(sid)
            here = {Path(e.path).name for e in await _list_dir(folder)}
            known = {n: p for n, p in known.items() if n in here}
            items = await plugins.plan(c, project, mc, {p["id"] for p in known.values()}, kind)
            with tempfile.TemporaryDirectory() as tmp:
                for i, item in enumerate(items):
                    with open(f"{tmp}/{i}.jar", "wb") as f:
                        await plugins.download(c, item, f)
                async with volume.batch_upload.aio(force=True) as up:
                    for i, item in enumerate(items):
                        up.put_file(f"{tmp}/{i}.jar", f"{folder}/{item['file']}")
            new = {x["file"]: {k: x[k] for k in ("id", "slug", "title", "version", "version_id")} for x in items}
            ids = {x["id"] for x in items}
            old = [n for n, p in known.items() if p["id"] in ids and n not in new]
            for name in old:  # the previous version of the same plugin
                try:
                    await volume.remove_file.aio(f"{folder}/{name}")
                except Exception:
                    pass
            await _plugins_note(sid, add=new, remove=old)
            return {"installed": [f"{x['title']} {x['version']}" for x in items]}
        return await _plugin_route(sid, req, work)

    @fastapi_app.put("/api/mc/servers/{sid}/plugins/{name}")
    async def mc_plugin_upload(sid: str, name: str, req: Request):
        """Raw upload of one .jar (plugin or mod). Applies at the next server start."""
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
                up.put_file(tmp.name, f"{await _plugin_dir(sid)}/{name}")
        return {"ok": True, "size": size}

    # ------------------------------------------------------------------ Windows VPS
    async def _win_state(show: bool = False) -> dict:
        st, disk = await asyncio.gather(*[(_dseen if show else _dget)(k) for k in ("win", "win_disk")])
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
        if isinstance(disk, dict) and disk.get("image_id"):
            st["disk"] = {"saved_at": disk.get("saved_at"), "mem_size": disk.get("mem_size"),
                          "mem_expires": disk.get("mem_expires") if disk.get("mem_id") else None}
        else:
            st["disk"] = None
        st["region"] = region
        st["sizes"] = {k: {**v, "cost_hour": win.size_cost(k, region)} for k, v in win.SIZES.items()}
        return st

    @fastapi_app.get("/api/win/status")
    async def win_status(req: Request):
        if not is_authed(req):
            return unauthorized()
        return {"ok": True, "state": await _win_state(show=True)}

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
        await state_dict.put.aio("win_cmd", {"action": "stop", "discard": bool(body.get("discard")), "at": time.time(),
                                               "call_id": st.get("call_id")})
        return {"ok": True}

    @fastapi_app.post("/api/win/anywhere")
    async def win_anywhere(req: Request):
        """No free machine in the region: also look in the rest of the world."""
        if not is_authed(req):
            return unauthorized()
        st = await _win_state()
        if st["status"] != "starting" or not st.get("ask"):
            return err("Windows is not waiting for a computer.", 409)
        await state_dict.put.aio("win_cmd", {"action": "anywhere", "at": time.time(), "call_id": st.get("call_id")})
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
            for image_id in {disk.get("image_id"), disk.get("mem_base")} - {None, "", win.clean_image(await _dget("win_base"))}:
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

    return friends_look
