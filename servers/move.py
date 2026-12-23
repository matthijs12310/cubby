"""Move everything to a Cubby on another Modal account. The page of it is in dashboard/moving.py.

The old Cubby makes a code. The new Cubby uses it one time, and gets a secret for this move. With that it downloads all
files and settings from the old one (`make_sender`, a small web app next to the dashboard) and puts them in its own
place (`receive`, a function). So no Modal token goes from one account to the other, and the new account does the work.

In the Dict of the old one:
  move_code   the code that was made: {hash, until}
  move_out    what happens: {step: "copying" or "done", hash, until, to, servers}
In the Dict of the new one:
  move_in     {step: "ready", "copying", "done" or "error", url, secret, what, call_id, problem, railway}
  move_in_at  {done, total}, in bytes
"""

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOUR = 3600
PART_BYTES = 16 * 1024 * 1024  # of one answer
FILES_IN_A_PART = 400
AT_ONCE = 8
TRIES = 6
UNFINISHED = ".cubby-moving"
MAX_SERVERS = 20  # the same as in dashboard/routes/servers.py

# What belongs to one server in the Dict. The rest is about a server that is on, or is made again by itself.
KEYS_OF_A_SERVER = ("mc_plugins", "mc_pic:icon", "mc_pic:game", "mc_pic:bg")
OTHER_KEYS = ("mc_playit", "minekube_keys", "railway", "theme")
MADE_AGAIN = ("jars", "bin")  # folders with programs


def hash_of(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _is_same(secret: str, saved: dict | None) -> bool:
    return bool(saved) and time.time() < saved["until"] and secrets.compare_digest(hash_of(secret), saved["hash"])


def _safe_path(data: Path, path: str) -> Path:
    """The other side is not trusted: a path may never point out of the folder."""
    parts = str(path).split("/")
    if not path or any(part in ("", ".", "..") or "\0" in part or "\\" in part for part in parts) or parts[0] in MADE_AGAIN:
        raise ValueError("bad path")
    place = data.joinpath(*parts)
    if any(folder.is_symlink() for folder in (place, *place.parents) if folder != data and data in folder.parents):
        raise ValueError("bad path")
    return place


# ---- the old Cubby


def make_sender(state, data: Path, reload):
    """The web app that gives the files. `reload`: see the newest files of the Volume."""
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import JSONResponse, Response

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def must_be_the_new_one(request: Request) -> dict:
        secret = request.headers.get("authorization", "").removeprefix("Bearer ")
        move = state.get("move_out")
        if not _is_same(secret, move):
            raise HTTPException(403, "The old Cubby stopped this move. Make a new code there.")
        if move["until"] - time.time() < HOUR / 2:  # it goes on as long as the new one asks things
            move["until"] = time.time() + HOUR
            state.put("move_out", move)
        return move

    @app.post("/begin")
    def begin(sent: dict):
        """The code becomes a secret that only this new Cubby knows."""
        if not _is_same(str(sent.get("code")), state.get("move_code")):
            raise HTTPException(403, "This code is used or too old. Make a new one.")
        servers = state.get("mc_servers") or {}
        if on := [config["name"] for server_id, config in servers.items() if state.get(f"mc_run:{server_id}")]:
            raise HTTPException(409, f"Stop this server on the old Cubby first: {', '.join(on)}")
        if not state.pop("move_code", None):  # two at once: only one gets it
            raise HTTPException(403, "This code is used. Make a new one.")
        secret = secrets.token_urlsafe(32)
        state.put("move_out", {"step": "copying", "hash": hash_of(secret), "until": time.time() + HOUR,
                               "to": str(sent.get("to") or ""), "servers": list(servers)})
        reload()
        files = _files_in(data)
        sizes = {server_id: 0 for server_id in servers}
        for path, size, *_ in files:
            parts = path.split("/")
            if parts[0] == "servers" and len(parts) > 1 and parts[1] in sizes:
                sizes[parts[1]] += size
        return {
            "secret": secret,
            "servers": [{"id": server_id, "name": config["name"], "icon": config.get("icon") or "",
                         "kind": config.get("kind") or "paper", "size": sizes[server_id]} for server_id, config in servers.items()],
            "files": len(files), "size": sum(size for _, size, *_ in files),
            "desktops": len(state.get("desktops") or {}),
        }

    @app.get("/list")
    def everything(request: Request):
        must_be_the_new_one(request)
        reload()
        return JSONResponse({"files": _files_in(data), "settings": _settings_in(state)})

    @app.post("/files")
    def files(request: Request, sent: list[tuple[str, int, int]]):
        """[[path, start, size]]. The answer is all these parts after each other."""
        must_be_the_new_one(request)
        if sum(size for *_, size in sent) > PART_BYTES or any(start < 0 or size < 0 for _, start, size in sent):
            raise HTTPException(400, "too much")
        answer = bytearray()
        for path, start, size in sent:
            try:
                with _safe_path(data, path).open("rb") as file:
                    file.seek(start)
                    part = file.read(size)
            except (OSError, ValueError):
                part = None
            if part is None or len(part) != size:
                raise HTTPException(409, f"This file changed on the old Cubby: {path[-80:]}")
            answer += part
        return Response(bytes(answer), media_type="application/octet-stream",
                        headers={"X-Hash": hashlib.sha256(answer).hexdigest()})

    @app.post("/done")
    def done(request: Request):
        """From now on the servers are on the new one. This one does not start them any more."""
        move = must_be_the_new_one(request)
        state.put("move_out", {**move, "step": "done", "until": time.time() + HOUR})
        state.pop("railway", None)  # only one of the two can use the login
        return {"ok": True}

    @app.post("/stop")
    def stop(request: Request):
        if must_be_the_new_one(request)["step"] == "copying":
            state.pop("move_out", None)
        return {"ok": True}

    return app


def _files_in(data: Path) -> list[list]:
    """[path, size, when it changed, rights] of all files that go along."""
    found = []
    for folder, folders, names in os.walk(data):
        here = Path(folder)
        if here == data:
            folders[:] = [name for name in folders if name not in MADE_AGAIN]
        for name in names:
            file = here / name
            if file.is_symlink() or not file.is_file() or name == "session.lock" or name.endswith(UNFINISHED):
                continue
            about = file.stat()
            found.append([file.relative_to(data).as_posix(), about.st_size, about.st_mtime, about.st_mode & 0o777])
    return found


def _settings_in(state) -> dict:
    servers = state.get("mc_servers") or {}
    keys = [*OTHER_KEYS, *[f"{name}:{server_id}" for server_id in servers for name in KEYS_OF_A_SERVER]]
    settings = {key: value for key in keys if (value := state.get(key)) is not None}
    pictures = {key: base64.b64encode(value).decode() for key, value in settings.items() if isinstance(value, bytes)}
    return {"mc_servers": servers, "pictures": pictures,
            "other": {key: value for key, value in settings.items() if key not in pictures}}


# ---- the new Cubby


class Problem(Exception):
    """With a text for the page."""


class OldCubby:
    def __init__(self, url: str, secret: str = ""):
        self.url = url
        self.secret = secret

    def ask(self, method: str, path: str, body=None) -> bytes:
        """Tries again when the network has a problem."""
        for number in range(1, TRIES + 1):
            request = urllib.request.Request(
                self.url + path, method=method, data=None if body is None else json.dumps(body).encode(),
                headers={"Authorization": f"Bearer {self.secret}", "Content-Type": "application/json", "User-Agent": "cubby"})
            try:
                with urllib.request.urlopen(request, timeout=180) as answer:
                    content = answer.read()
                    if answer.headers.get("X-Hash") not in (None, hashlib.sha256(content).hexdigest()):
                        raise OSError("this part arrived broken")
                    return content
            except urllib.error.HTTPError as error:
                if error.code < 500 and error.code != 429:
                    raise Problem(_text_of(error)) from error
                problem = error
            except OSError as error:
                problem = error
            if number < TRIES:
                time.sleep(2 ** number / 2)
        raise Problem(f"The old Cubby is not answering ({type(problem).__name__}). Does that account still have credit?")


def _text_of(error: urllib.error.HTTPError) -> str:
    try:
        return str(json.loads(error.read())["detail"])[:200]
    except Exception:
        return f"The old Cubby gave no good answer ({error.code})."


def receive(state, volume, data: Path) -> None:
    """Gets everything. Did it stop half way? Then the next time it only gets what is not there yet."""
    move = state.get("move_in")
    if not move or move["step"] == "done":
        return
    old = OldCubby(move["url"], move["secret"])
    try:
        volume.reload()
        everything = json.loads(old.ask("GET", "/list"))
        servers = _new_servers(state, everything["settings"]["mc_servers"])
        _get_files(state, old, data, everything["files"], set(servers))
        volume.commit()
        old.ask("POST", "/done")  # first, so a world is never on in two places
        _save_settings(state, everything["settings"], servers)
    except Exception as error:
        print(f"[move] {error!r}", flush=True)
        text = str(error) if isinstance(error, Problem) else f"Something went wrong: {type(error).__name__} {str(error)[:120]}"
        _change(state, step="error", problem=text)
        return
    # The listeners on Railway still call the old dashboard. The dashboard changes that, see dashboard/moving.py.
    has_railway = "railway" in everything["settings"]["other"]
    state.put("moved_here", time.time())
    _change(state, step="done", secret="", problem="", at=time.time(),
            railway=[server_id for server_id, config in servers.items() if has_railway and config.get("gate_service")])


def _change(state, **changes) -> None:
    if move := state.get("move_in"):  # not there: you stopped it
        state.put("move_in", {**move, **changes})


def _new_servers(state, servers: dict) -> dict:
    here = state.get("mc_servers") or {}
    if both := [config["name"] for server_id, config in servers.items() if server_id in here]:
        raise Problem(f"This Cubby already has: {', '.join(both)}. Delete it here first.")
    if len(here) + len(servers) > MAX_SERVERS:
        raise Problem(f"A Cubby can have {MAX_SERVERS} servers. Delete some first.")
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", server_id) for server_id in servers):
        raise Problem("The old Cubby has a server with a bad name.")
    return servers


def _get_files(state, old: OldCubby, data: Path, files: list, servers: set[str]) -> None:
    wanted = []
    total = done = 0
    for path, size, changed_at, rights in files:
        try:
            place = _safe_path(data, path)
        except ValueError:
            raise Problem(f"The old Cubby has a file with a bad name: {str(path)[-80:]}") from None
        parts = path.split("/")
        total += size
        is_of_a_server = parts[0] == "servers" and len(parts) > 2 and parts[1] in servers
        # A file of your own that has the same name stays as it is.
        if place.is_file() and (place.stat().st_size == size or not is_of_a_server):
            done += size
            continue
        wanted.append((path, place, size, changed_at, int(rights) & 0o777))

    lock = threading.Lock()
    told_at = 0.0

    def count(size: int) -> None:
        nonlocal done, told_at
        with lock:
            done += size
            if time.time() - told_at < 1:
                return
            told_at = time.time()
            at = done
        state.put("move_in_at", {"done": at, "total": total})

    def finish(place: Path, changed_at: float, rights: int) -> None:
        unfinished = place.with_name(place.name + UNFINISHED)
        os.utime(unfinished, (changed_at, changed_at))
        unfinished.chmod(rights | 0o600)
        unfinished.replace(place)

    def get_small(group: list) -> None:
        content = old.ask("POST", "/files", [(path, 0, size) for path, _, size, *_ in group])
        start = 0
        for _, place, size, changed_at, rights in group:
            place.parent.mkdir(parents=True, exist_ok=True)
            place.with_name(place.name + UNFINISHED).write_bytes(content[start:start + size])
            finish(place, changed_at, rights)
            start += size
        count(len(content))

    def get_part(path: str, unfinished: Path, start: int, size: int) -> None:
        content = old.ask("POST", "/files", [(path, start, size)])
        with unfinished.open("r+b") as file:
            file.seek(start)
            file.write(content)
        count(size)

    count(0)
    with ThreadPoolExecutor(AT_ONCE) as workers:
        try:
            for _ in workers.map(get_small, _in_groups([file for file in wanted if file[2] <= PART_BYTES])):
                pass
            for path, place, size, changed_at, rights in wanted:
                if size <= PART_BYTES:
                    continue
                place.parent.mkdir(parents=True, exist_ok=True)
                unfinished = place.with_name(place.name + UNFINISHED)
                unfinished.write_bytes(b"")
                parts = [workers.submit(get_part, path, unfinished, start, min(PART_BYTES, size - start))
                         for start in range(0, size, PART_BYTES)]
                for part in parts:
                    part.result()
                finish(place, changed_at, rights)
        except BaseException:
            workers.shutdown(wait=False, cancel_futures=True)
            raise
    wrong = [path for path, place, size, *_ in wanted if not place.is_file() or place.stat().st_size != size]
    if wrong:
        raise Problem(f"{len(wrong)} files did not arrive. Try again.")
    state.put("move_in_at", {"done": total, "total": total})


def _in_groups(files: list) -> list[list]:
    """Many small files in one answer."""
    groups, size = [[]], 0
    for file in files:
        if groups[-1] and (size + file[2] > PART_BYTES or len(groups[-1]) >= FILES_IN_A_PART):
            groups.append([])
            size = 0
        groups[-1].append(file)
        size += file[2]
    return [group for group in groups if group]


def _save_settings(state, settings: dict, servers: dict) -> None:
    known = {f"{name}:{server_id}" for server_id in servers for name in KEYS_OF_A_SERVER}
    for key, value in settings["pictures"].items():
        if key in known:
            state.put(key, base64.b64decode(value))
    for key, value in settings["other"].items():
        if key in ("mc_playit", "minekube_keys"):
            value = {**(state.get(key) or {}), **value}
        if key in known or key in OTHER_KEYS:
            state.put(key, value)
    state.put("mc_servers", {**(state.get("mc_servers") or {}), **servers})  # the last one: now you see them
