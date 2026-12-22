"""A desktop: a Modal Sandbox with Windows or Linux in it, watched by the `desktop_session` function.

Flow (runs inside `desktop_session`, a small CPU function, one per session):
  1. Boot the saved disk (filesystem snapshot), or a clean system.
  2. Windows only: make sure TightVNC (for the viewer in the page) and RDP are on; set passwords.
  3. Publish the addresses of the screen (VNC) and Remote Desktop in the Dict.
  4. Every few seconds: handle Stop requests, and stop when nobody has watched the desktop (in the page or with RDP)
     for `idle_min` minutes, or at the time limit.
  5. On stop: save the disk (filesystem snapshot; Windows also a memory snapshot if you want), delete unused old ones.

What is saved in the Dict: "desktops" (the settings of all desktops, see dashboard/desktop_settings.py), and per desktop
(class Saved): state (live), cmd (stop, or "anywhere": also look outside the region), disk (saved disk), creds
(passwords) and viewer_at (someone watches). "win_base" is a clean Windows with the viewer in it.
"""

import queue
import secrets
import socket
import ssl
import threading
import time

import modal

from . import linux, windows
from .pricing import SANDBOX_CPU, SANDBOX_GIB, region_multiplier

VNC_PORT = 5900
RDP_PORT = 3389

SYSTEMS = {"windows": "Windows", **{name: distro["name"] for name, distro in linux.DISTROS.items()}}
# "cpu": the most it can use, "cpu_min": what is always yours and always paid.
SIZES = {
    "xs": {"cpu": 2, "cpu_min": 0.25, "memory": 2048, "label": "2 CPU, 2 GB"},  # too small for Windows
    "s": {"cpu": 2, "cpu_min": 0.5, "memory": 4096, "label": "2 CPU, 4 GB"},
    "m": {"cpu": 4, "cpu_min": 1, "memory": 8192, "label": "4 CPU, 8 GB"},
    "l": {"cpu": 8, "cpu_min": 2, "memory": 16384, "label": "8 CPU, 16 GB"},
}
WINDOWS_CPU, WINDOWS_GIB = 0.2129, 0.0240  # per hour, from Modal's Windows Sandbox docs
ASK_AFTER_S = 20  # no free machine in the region for this long: ask if it may be anywhere


def sizes_of(system: str) -> dict:
    return {name: size for name, size in SIZES.items() if system != "windows" or name != "xs"}


def size_cost(system: str, name: str, region: str | None = None) -> dict:
    """Price per hour: "low" = it does nothing, "high" = it uses all of its CPU."""
    size = SIZES[name]
    cpu, gib = (WINDOWS_CPU, WINDOWS_GIB) if system == "windows" else (SANDBOX_CPU, SANDBOX_GIB)
    memory = size["memory"] / 1024 * gib
    m = region_multiplier(region)
    return {"low": round((size["cpu_min"] * cpu + memory) * m, 4), "high": round((size["cpu"] * cpu + memory) * m, 4)}


class Saved:
    """The things of one desktop in the Dict. The first Windows is older than the other desktops and has other names."""

    NAMES = ("state", "cmd", "disk", "creds", "viewer_at")

    def __init__(self, state_dict, desktop_id: str):
        self.dict = state_dict
        self.id = desktop_id

    @staticmethod
    def key(desktop_id: str, name: str) -> str:
        if desktop_id == "windows":
            return "win" if name == "state" else f"win_{name}"
        return f"desktop_{name}:{desktop_id}"

    def get(self, name: str):
        """None when it is not there. All of them but viewer_at are dicts."""
        value = self.dict.get(self.key(self.id, name))
        return value if isinstance(value, dict) or name == "viewer_at" else None

    def put(self, name: str, value) -> None:
        self.dict[self.key(self.id, name)] = value

    def pop(self, name: str) -> None:
        self.dict.pop(self.key(self.id, name), None)


def default_state() -> dict:
    return {
        "status": "stopped",  # stopped, starting, running, saving, error
        "step": "Stopped",
        "call_id": None,
        "sandbox_id": None,
        "size": None,
        "vnc": None,  # [host, port] (TLS)
        "rdp": None,  # [host, port] (TCP)
        "started_at": None,
        "ready_at": None,
        "idle_min": None,
        "max_hours": None,
        "last_active_at": None,
        "error": None,
        "progress": None,  # 0-1, how far the start or the stop is
        "ask": False,  # no free machine in the region: may it be anywhere?
    }


# How far each step is, for the Start and Stop button.
START_AT = {"Starting": 0.05, "Installing": 0.1, "Waiting": 0.15, "No": 0.15, "Resuming": 0.4, "Booting": 0.45, "Setting": 0.55, "Saving": 0.9}
STOP_AT = {"Saving disk": 0.3, "Saving memory": 0.6, "Stopping": 0.9}


class Aborted(Exception):
    """Stop was pressed before the desktop was ready."""


def new_creds(system: str) -> dict:
    # A VNC password has 8 characters at most. The screen is only reached through the dashboard, but the tunnel itself
    # is public, so it still gets a random password. On Linux it is also the one for Remote Desktop: that is the same screen.
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    vnc = "".join(secrets.choice(alphabet) for _ in range(8))
    if system != "windows":
        return {"vnc_pw": vnc, "admin_pw": vnc}
    return {"vnc_pw": vnc, "admin_pw": "Mcg-" + "".join(secrets.choice(alphabet) for _ in range(14)) + "9!"}


def _vnc_greets(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=6) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as s:
                s.settimeout(6)
                return s.recv(4) == b"RFB "
    except Exception:
        return False


def _rdp_in_use(sb, system: str) -> bool:
    try:
        if system == "windows":
            p = sb.exec("cmd", "/c", f"netstat -an | findstr \":{RDP_PORT}\" | findstr ESTABLISHED", timeout=30)
        else:  # state 01 is "connected"
            p = sb.exec("bash", "-c", f"grep -hE '^ *[0-9]+: [0-9A-F]+:{RDP_PORT:04X} [0-9A-F]+:[0-9A-F]+ 01 ' /proc/net/tcp*", timeout=30)
        out = p.stdout.read()
        p.wait()
        return bool(out.strip())
    except Exception:
        return False


def run_session(state_dict, call_id: str, desktop_id: str, config: dict, region: str | None) -> dict:
    """Default: boot the saved disk (filesystem snapshot) in `region` (~6-10 s); open apps close on stop.
    "keep_apps" (Windows only): also save a memory snapshot on stop and resume from it (~3-8 s, open apps stay).
    Modal can't pin the region for those, so they run in US East, and they expire 7 days after the first snapshot of
    a chain."""
    saved = Saved(state_dict, desktop_id)
    system, size = config["system"], config["size"]
    idle_min, max_hours, keep_disk = float(config["idle_min"]), float(config["max_hours"]), config["keep_files"]
    is_windows, name = system == "windows", SYSTEMS[system]
    fast_resume = is_windows and config["keep_apps"]
    spec = SIZES[size]
    st = default_state()
    st.update(status="starting", step="Starting", call_id=call_id, size=size, started_at=time.time(),
              idle_min=idle_min, max_hours=max_hours, last_active_at=time.time(), system=system)
    t0 = time.time()

    # A start can wait long for a machine. Stop must work then too, so a thread listens until the desktop is up.
    # After such a stop this session writes nothing any more: a new one may already be running.
    lock = threading.Lock()
    aborted = threading.Event()
    up = threading.Event()

    def publish(**kw):
        with lock:
            if aborted.is_set():
                return
            st.update(kw)
            if "step" in kw:
                step = str(kw["step"])
                st["progress"] = (0.75 if step == "Waiting for the desktop" else START_AT.get(step.split()[0])
                                  if st["status"] == "starting" else STOP_AT.get(step))
            saved.put("state", dict(st))
        print(f"[{desktop_id} {time.time() - t0:5.1f}s] {st['status']}: {st['step']}", flush=True)

    def stop_early():
        while not up.wait(2):
            try:
                cmd = saved.get("cmd")
            except Exception:
                continue
            if isinstance(cmd, dict) and cmd.get("call_id") == call_id and cmd.get("action") != "anywhere":
                with lock:
                    aborted.set()
                    saved.put("state", default_state())
                    saved.pop("cmd")
                print("[desktop] stopped before the desktop was ready", flush=True)
                for x in made:
                    end_sandbox(x)
                return

    made: list = []  # every sandbox of this session, so none is left running
    looking: list[threading.Thread] = []

    def got(new_sb):
        made.append(new_sb)
        if aborted.is_set():
            raise Aborted
        return new_sb

    def find_machine(app, command, kwargs):
        """The first free machine. In the region first. When that takes long the page asks if it may be anywhere, and
        a yes starts a second search next to the first one."""
        found: queue.Queue = queue.Queue()
        chosen = threading.Event()

        def look(where):
            while not (chosen.is_set() or aborted.is_set()):
                try:
                    new_sb = modal.Sandbox.create(*command, app=app, **({"region": where} if where else {}), **kwargs)
                    made.append(new_sb)
                    new_sb.tunnels(timeout=900)  # from here on it really runs
                    with lock:
                        late = chosen.is_set() or aborted.is_set()
                        chosen.set()
                    if late:
                        end_sandbox(new_sb)
                    else:
                        found.put(new_sb)
                    return
                except Exception as e:
                    print(f"[desktop] no machine in {where or 'any region'}: {e!r}", flush=True)
                    if not where:
                        found.put(e)
                        return
                    late_wait.wait(15)  # then look again

        def start(where):
            t = threading.Thread(target=look, args=(where,), daemon=True)
            looking.append(t)
            t.start()

        late_wait = threading.Event()
        place = "Europe" if (region or "").startswith("eu") else region
        publish(step="Waiting for a machine")
        start(region or None)
        since, asked, wide = time.time(), False, not region
        while True:
            try:
                new_sb = found.get(timeout=0.5)
            except queue.Empty:
                if aborted.is_set():
                    raise Aborted from None
                if wide:
                    continue
                if not asked and time.time() - since > ASK_AFTER_S:
                    asked = True
                    publish(step=f"No free computer in {place} yet", ask=True)
                cmd = saved.get("cmd") if asked else None
                if isinstance(cmd, dict) and cmd.get("action") == "anywhere" and cmd.get("call_id") == call_id:
                    wide = True
                    saved.pop("cmd")
                    publish(step="Waiting for a machine", ask=False)
                    start(None)
                continue
            late_wait.set()
            if isinstance(new_sb, Exception):
                raise new_sb
            publish(ask=False)
            return got(new_sb)

    publish(step="Starting")
    old_cmd = saved.get("cmd")
    if isinstance(old_cmd, dict) and old_cmd.get("call_id") != call_id:
        saved.pop("cmd")
    threading.Thread(target=stop_early, daemon=True).start()

    creds = saved.get("creds")
    if not creds or not creds.get("vnc_pw"):
        creds = new_creds(system)
        saved.put("creds", creds)

    disk = saved.get("disk")
    disk = disk if disk and disk.get("image_id") else None
    mem_ok = bool(
        fast_resume and disk and disk.get("mem_id") and disk.get("mem_size") == size
        and int(disk.get("setup_version") or 0) >= windows.SETUP_VERSION  # a resumed Windows gets no new setup
        # A restored snapshot keeps the expiry of the first snapshot in its chain (7 days); start a new
        # chain from the disk image well before that.
        and float(disk.get("mem_expires") or 0) - time.time() > 12 * 3600
    )
    sb = None
    resumed = False
    try:
        app = modal.App.lookup(state_dict_app_name(), create_if_missing=True)
        chain_base = ""  # "" = Modal's base image (never deleted)
        if mem_ok:
            publish(step=f"Resuming {name}")
            try:
                sb = got(modal.Sandbox._experimental_from_snapshot(modal.SandboxSnapshot.from_id(disk["mem_id"])))
                sb.tunnels(timeout=90)  # fails fast if the restored sandbox died
                resumed = True
                chain_base = disk.get("mem_base") or ""
            except Exception as e:
                if aborted.is_set():
                    raise Aborted from e
                print(f"[desktop] memory snapshot restore failed, booting the disk: {e!r}", flush=True)
                end_sandbox(sb)
                sb = None
                disk = {k: v for k, v in disk.items() if not k.startswith("mem_")}
                saved.put("disk", disk)
                publish(step="Booting saved disk")
        if sb is None:
            # No saved files: a clean Windows that has the viewer already, or at the very first start the system itself.
            base = state_dict.get("win_base") if is_windows else None
            base = base["image_id"] if isinstance(base, dict) and base.get("setup_version") == windows.SETUP_VERSION else ""
            chain_base = disk["image_id"] if disk else base
            if chain_base:
                image = modal.Image.from_id(chain_base)
            elif is_windows:
                image = windows.image()
            else:
                publish(step=f"Installing {name}. Only the first time, a few minutes")
                image = linux.image(system, config["look"])
                image.build(app)
                if aborted.is_set():
                    raise Aborted
            kwargs = dict(
                image=image, cpu=(spec["cpu_min"], spec["cpu"]), memory=spec["memory"],
                # The watcher enforces max_hours; these are backstops if it ever dies. Restored snapshots
                # keep these values, so they are fixed (Modal's idle limit counts tunnel use and execs).
                timeout=24 * 3600, idle_timeout=2 * 3600,
                encrypted_ports=[VNC_PORT], unencrypted_ports=[RDP_PORT],
            )
            command = ()
            if not is_windows:  # a virtual machine: programs in it can do all that they can on a normal Linux
                command = linux.command(config["look"])
                kwargs.update(runtime="vm", secrets=[modal.Secret.from_dict({"PASSWORD": creds["admin_pw"]})])
            if fast_resume and keep_disk:
                publish(step="Waiting for a machine")
                sb = got(modal.Sandbox.create(app=app, _experimental_enable_snapshot=True, **kwargs))
            else:
                sb = find_machine(app, command, kwargs)
        publish(sandbox_id=sb.object_id, step=f"Resuming {name}" if resumed else "Booting saved disk" if disk else f"Booting {name}")

        needs_setup = is_windows and (not disk or int(disk.get("setup_version") or 0) < windows.SETUP_VERSION)
        if is_windows and not resumed and (needs_setup or creds.get("set_on") != (disk or {}).get("image_id")):
            publish(step="Setting up remote desktop")
            windows.set_up(sb, creds)

        tun = sb.tunnels()
        vnc = list(tun[VNC_PORT].tls_socket)
        rdp = list(tun[RDP_PORT].tcp_socket)
        publish(vnc=vnc, rdp=rdp, step="Waiting for the desktop")
        deadline = time.time() + 180
        while not _vnc_greets(*vnc):
            if time.time() > deadline:
                raise RuntimeError("The screen did not start in 3 minutes")
            time.sleep(1)
        try:
            p = sb.exec(*(("cmd", "/c", "echo %MODAL_REGION%") if is_windows else ("printenv", "MODAL_REGION")), timeout=30)
            st["where"] = p.stdout.read().strip() or None
            p.wait()
        except Exception:
            pass
        up.set()  # from here on _watch looks for a stop
        if needs_setup and not resumed and (keep_disk or not chain_base):
            # Save the disk right away, so the next boot skips the install even if this session crashes.
            publish(step="Saving disk")
            if keep_disk:
                image_id = _save_disk(saved, sb, chain_base=chain_base if fast_resume else None)
            else:
                image_id = sb.snapshot_filesystem(timeout=900, ttl=None).object_id
            if not disk and not chain_base:
                old_base = state_dict.get("win_base")
                state_dict["win_base"] = {"image_id": image_id, "setup_version": windows.SETUP_VERSION}
                if isinstance(old_base, dict):
                    delete_image(old_base["image_id"])
        publish(status="running", step="Running", ready_at=time.time(), last_active_at=time.time())

        reason = _watch(saved, sb, st, publish, idle_min, max_hours)
        if sb.poll() is not None:
            publish(status="stopped", step="Stopped",
                    error=None if reason == "stop" else f"{name} ended on its own (Modal limit or crash).")
            return dict(st)

        cmd = saved.get("cmd") or {}
        if keep_disk and not (isinstance(cmd, dict) and cmd.get("discard")):
            publish(status="saving", step="Saving disk")
            _save_disk(saved, sb, chain_base=chain_base if fast_resume else None)
            if fast_resume:
                publish(step="Saving memory")
                _save_memory(saved, sb, size, chain_base, inherited=resumed)
        publish(step="Stopping")
    except Exception as e:
        if not aborted.is_set():
            print(f"desktop error: {e!r}", flush=True)
        publish(status="error", step="Failed", error=str(e)[:300])
    finally:
        up.set()
        for x in made:
            end_sandbox(x)
        if not aborted.is_set():
            saved.pop("cmd")
    if st["status"] != "error":
        publish(**{**default_state(), "step": "Stopped"})
    # A search that is still busy could get a machine after this. It ends that machine itself, so wait for it.
    for t in looking:
        t.join(1200)
    return dict(st)


def end_sandbox(sb) -> None:
    if sb is not None:
        try:
            sb.terminate()
        except Exception:
            pass


def _watch(saved: Saved, sb, st, publish, idle_min, max_hours) -> str:
    started = time.time()
    last_rdp_check = 0.0
    while True:
        time.sleep(5)
        if sb.poll() is not None:
            return "ended"
        cmd = saved.get("cmd")
        if isinstance(cmd, dict) and cmd.get("action") == "stop":
            return "stop"
        now = time.time()
        if now - started > max_hours * 3600:
            print("time limit reached", flush=True)
            return "limit"
        viewer = saved.get("viewer_at") or 0
        active = now - float(viewer) < 45
        if not active and now - last_rdp_check > 30:
            last_rdp_check = now
            active = _rdp_in_use(sb, st["system"])
        if active:
            if now - st["last_active_at"] > 25:
                publish(last_active_at=now)
        elif idle_min > 0 and now - st["last_active_at"] > idle_min * 60:
            print("idle limit reached", flush=True)
            return "idle"


def _save_disk(saved: Saved, sb, chain_base: str | None) -> str:
    """Durable save: a filesystem snapshot (kept until replaced; it does not need older images).

    chain_base: image the memory-snapshot chain booted from, or None when this save ends the chain.
    Memory snapshots break if that image is deleted, so it is kept while the chain lives.
    """
    old = saved.get("disk") or {}
    img = sb.snapshot_filesystem(timeout=900, ttl=None)
    new = {"image_id": img.object_id, "saved_at": time.time(), "setup_version": windows.SETUP_VERSION}
    if chain_base is not None:
        new.update({k: v for k, v in old.items() if k.startswith("mem_")})
    saved.put("disk", new)
    if creds := saved.get("creds"):
        saved.put("creds", {**creds, "set_on": img.object_id})
    for image_id in {old.get("image_id"), old.get("mem_base")} - {img.object_id, chain_base, None, "", clean_image(saved.dict.get("win_base"))}:
        delete_image(image_id)
    return img.object_id


def _save_memory(saved: Saved, sb, size: str, chain_base: str, inherited: bool) -> None:
    """Fast-resume save: a memory snapshot (expires 7 days after the first one of its chain). Ends the sandbox."""
    disk = saved.get("disk") or {}
    try:
        snap = sb._experimental_snapshot()
    except Exception as e:
        print(f"[desktop] memory snapshot failed (next start boots the disk): {e!r}", flush=True)
        saved.put("disk", {k: v for k, v in disk.items() if not k.startswith("mem_")})
        if chain_base not in ("", disk.get("image_id"), clean_image(saved.dict.get("win_base"))):
            delete_image(chain_base)
        return
    expires = float(disk.get("mem_expires") or 0) if inherited else time.time() + 7 * 24 * 3600
    old_base = disk.get("mem_base")
    saved.put("disk", {**disk, "mem_id": snap.object_id, "mem_size": size, "mem_expires": expires,
                       "mem_saved_at": time.time(), "mem_base": chain_base})
    if old_base and old_base not in (chain_base, disk.get("image_id"), clean_image(saved.dict.get("win_base"))):
        delete_image(old_base)  # image of the previous, now replaced chain


def clean_image(base) -> str:
    """The image of the clean Windows. It is never deleted with the saved files."""
    return base.get("image_id") or "" if isinstance(base, dict) else ""


def delete_image(image_id: str) -> None:
    try:
        modal.Image.objects.delete(image_id)
    except Exception as e:
        print(f"could not delete old disk {image_id}: {e}", flush=True)


def state_dict_app_name() -> str:
    import os

    return os.environ.get("MCG_MODAL_APP_NAME") or os.environ.get("MODAL_APP_NAME") or "modal-cloud-gaming"
