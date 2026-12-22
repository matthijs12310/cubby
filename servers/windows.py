"""Windows VPS: one Modal Windows Sandbox, watched by the `win_session` function.

Flow (runs inside `win_session`, a small CPU function, one per session):
  1. Boot Windows from the saved disk (filesystem snapshot) or Modal's base image.
  2. Make sure TightVNC (for the in-dashboard noVNC viewer) and RDP are on; set passwords.
  3. Publish the VNC/RDP tunnel addresses in the Dict.
  4. Every few seconds: handle Stop/Restart requests, and stop when nobody has watched
     the desktop (dashboard viewer or RDP) for `idle_min` minutes, or at the time limit.
  5. On stop: save the disk (filesystem snapshot; optional memory snapshot), delete unused old ones.

Dict keys: "win" (live state), "win_cmd" (stop, or "anywhere": also look outside the region), "win_disk" (saved disk),
"win_base" (a clean Windows with the viewer in it, made at the first start), "win_creds" (passwords).
"""

import queue
import secrets
import socket
import ssl
import threading
import time

import modal

from .pricing import region_multiplier

BASE_IMAGE = "modal/base/windows-server:latest"
VNC_PORT = 5900
RDP_PORT = 3389
TIGHTVNC_MSI = "https://www.tightvnc.com/download/2.8.91/tightvnc-2.8.91-gpl-setup-64bit.msi"
SETUP_VERSION = 3  # bump when SETUP_PS changes so old saved disks get the new setup

# "cpu": the most it can use, "cpu_min": what is always yours and always paid. Prices from Modal's Windows Sandbox docs.
SIZES = {
    "s": {"cpu": 2, "cpu_min": 0.5, "memory": 4096, "label": "2 CPU, 4 GB"},
    "m": {"cpu": 4, "cpu_min": 1, "memory": 8192, "label": "4 CPU, 8 GB"},
    "l": {"cpu": 8, "cpu_min": 2, "memory": 16384, "label": "8 CPU, 16 GB"},
}
ASK_AFTER_S = 20  # no free machine in the region for this long: ask if it may be anywhere
CPU_HOUR = 0.2129
GIB_HOUR = 0.0240


def size_cost(key: str, region: str | None = None) -> dict:
    """Price per hour: "low" = Windows does nothing, "high" = it uses all of its CPU."""
    s = SIZES.get(key) or SIZES["s"]
    memory = s["memory"] / 1024 * GIB_HOUR
    m = region_multiplier(region)
    return {"low": round((s["cpu_min"] * CPU_HOUR + memory) * m, 4), "high": round((s["cpu"] * CPU_HOUR + memory) * m, 4)}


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
START_AT = {"Starting": 0.05, "Waiting": 0.15, "Europe": 0.15, "No": 0.15, "Resuming": 0.4, "Booting": 0.45, "Setting": 0.55, "Saving": 0.9}
STOP_AT = {"Saving disk": 0.3, "Saving memory": 0.6, "Stopping": 0.9}


class Aborted(Exception):
    """Stop was pressed before Windows was ready."""


def new_creds() -> dict:
    # TightVNC passwords are max 8 characters. VNC is only reached through the dashboard proxy,
    # but the tunnel itself is public, so it still gets a random password.
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    vnc = "".join(secrets.choice(alphabet) for _ in range(8))
    admin = "Mcg-" + "".join(secrets.choice(alphabet) for _ in range(14)) + "9!"
    return {"vnc_pw": vnc, "admin_pw": admin}


# Windows auto-logs in as Administrator with the password in the LSA secret "DefaultPassword".
# When we change the password (for RDP), that secret must change too, or a cold boot of the
# saved disk stops at "The user name or password is incorrect".
LSA_STORE_CS = """
using System;
using System.Runtime.InteropServices;
public static class McgLsa {
  [StructLayout(LayoutKind.Sequential)] struct US { public UInt16 Length; public UInt16 MaximumLength; public IntPtr Buffer; }
  [StructLayout(LayoutKind.Sequential)] struct OA { public int Length; public IntPtr RootDirectory; public IntPtr ObjectName;
    public uint Attributes; public IntPtr SecurityDescriptor; public IntPtr SecurityQualityOfService; }
  [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr s, ref OA a, uint access, out IntPtr h);
  [DllImport("advapi32.dll")] static extern uint LsaStorePrivateData(IntPtr h, ref US key, ref US data);
  [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr h);
  [DllImport("advapi32.dll")] static extern uint LsaNtStatusToWinError(uint s);
  static US Make(string s) { var u = new US(); u.Buffer = Marshal.StringToHGlobalUni(s);
    u.Length = (UInt16)(s.Length * 2); u.MaximumLength = (UInt16)(s.Length * 2 + 2); return u; }
  public static uint Store(string key, string value) {
    var a = new OA(); a.Length = Marshal.SizeOf(typeof(OA)); IntPtr h;
    uint r = LsaOpenPolicy(IntPtr.Zero, ref a, 0x000F0FFF, out h);
    if (r != 0) return LsaNtStatusToWinError(r);
    var k = Make(key); var v = Make(value);
    r = LsaStorePrivateData(h, ref k, ref v);
    LsaClose(h); Marshal.FreeHGlobal(k.Buffer); Marshal.FreeHGlobal(v.Buffer);
    return LsaNtStatusToWinError(r);
  }
}
"""


# RDP and the browser view share one desktop. Two things are needed for that:
# - ForceAutoLogon off. Modal's image has it on: Windows then signs in on the screen again the moment
#   RDP takes the desktop over, which ends RDP with "another connection was made to the remote computer".
#   (AutoAdminLogon stays on, so Windows still signs in by itself at boot.)
# - When RDP closes, a task gives the desktop back to the screen, so the browser view works again.
#   The desktop is also "Disc" for a moment while RDP takes it over, so the task waits until it is free
#   for 3 checks and no RDP client is connected or connecting.
CONSOLE_RETURN_PS = r"""
$free = 0
for ($i = 0; $i -lt 120; $i++) {
  Start-Sleep -Seconds 1
  $row = @(query session) -match '^\s+Administrator\s+\d+\s+Disc' | Select-Object -First 1
  if (-not $row) { $free = 0; if ($i -ge 4) { exit }; continue }
  if (Get-NetTCPConnection -LocalPort 3389 -State Established -ErrorAction SilentlyContinue) { $free = 0; continue }
  $free++
  if ($free -ge 3 -and $row -match 'Administrator\s+(\d+)\s+Disc') { tscon $Matches[1] /dest:console; exit }
}
"""


def rdp_share_ps() -> list[str]:
    log = "Microsoft-Windows-TerminalServices-LocalSessionManager/Operational"
    return [
        "Set-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon' -Name ForceAutoLogon -Value 0",
        "New-Item -ItemType Directory -Force 'C:\\ProgramData\\mcg' | Out-Null",
        f"Set-Content 'C:\\ProgramData\\mcg\\console-return.ps1' @'{CONSOLE_RETURN_PS}'@",
        # Event 24 = a session was disconnected.
        f"schtasks /create /f /tn McgConsoleReturn /ru SYSTEM /sc ONEVENT /ec '{log}' /mo '*[System[(EventID=24)]]'"
        " /tr 'powershell -NoProfile -ExecutionPolicy Bypass -File C:\\ProgramData\\mcg\\console-return.ps1'",
    ]


def setup_ps(creds: dict) -> str:
    vnc_pw = creds["vnc_pw"]
    admin_pw = creds["admin_pw"].replace("'", "''")
    return "\n".join([
        "$ErrorActionPreference = 'Continue'",
        # TightVNC (for the dashboard viewer), only when missing.
        "if (-not (Get-Service tvnserver -ErrorAction SilentlyContinue)) {",
        "  $msi = \"$env:TEMP\\tvnc.msi\"",
        f"  Invoke-WebRequest -UseBasicParsing '{TIGHTVNC_MSI}' -OutFile $msi",
        "  $p = Start-Process msiexec.exe -Wait -PassThru -ArgumentList @('/i', $msi, '/quiet', '/norestart',"
        " 'ADDLOCAL=Server', 'SERVER_REGISTER_AS_SERVICE=1', 'SERVER_ADD_FIREWALL_EXCEPTION=1', 'SERVER_ALLOW_SAS=1',"
        " 'SET_USEVNCAUTHENTICATION=1', 'VALUE_OF_USEVNCAUTHENTICATION=1',"
        f" 'SET_PASSWORD=1', 'VALUE_OF_PASSWORD={vnc_pw}',"
        " 'SET_USECONTROLAUTHENTICATION=1', 'VALUE_OF_USECONTROLAUTHENTICATION=1',"
        f" 'SET_CONTROLPASSWORD=1', 'VALUE_OF_CONTROLPASSWORD={vnc_pw}')",
        "  \"vnc msi exit: $($p.ExitCode)\"",
        "  Remove-Item $msi -ErrorAction SilentlyContinue",
        "}",
        # RDP on (NLA stays on, the Windows default), firewall open.
        "Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' -Name fDenyTSConnections -Value 0",
        "Enable-NetFirewallRule -DisplayGroup 'Remote Desktop' -ErrorAction SilentlyContinue",
        # New Administrator password, and the same one for auto-logon.
        f"net user Administrator '{admin_pw}' | Out-Null",
        f"Add-Type -TypeDefinition @'\n{LSA_STORE_CS}\n'@",
        f"\"autologon secret: \" + [McgLsa]::Store('DefaultPassword', '{admin_pw}')",
        *rdp_share_ps(),
        # The desktop must not lock or sleep while nobody watches it.
        "powercfg /change monitor-timeout-ac 0; powercfg /change standby-timeout-ac 0",
        "Set-ItemProperty 'HKCU:\\Control Panel\\Desktop' -Name ScreenSaveActive -Value 0 -ErrorAction SilentlyContinue",
        "Start-Service tvnserver -ErrorAction SilentlyContinue",
        "\"setup ok\"",
    ])


def _vnc_greets(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=6) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as s:
                s.settimeout(6)
                return s.recv(4) == b"RFB "
    except Exception:
        return False


def _rdp_in_use(sb) -> bool:
    try:
        p = sb.exec("cmd", "/c", f"netstat -an | findstr \":{RDP_PORT}\" | findstr ESTABLISHED", timeout=30)
        out = p.stdout.read()
        p.wait()
        return "ESTABLISHED" in out
    except Exception:
        return False


def run_session(state_dict, call_id: str, size: str, idle_min: float, max_hours: float, keep_disk: bool,
                region: str | None, fast_resume: bool = False) -> dict:
    """Default: boot the saved disk (filesystem snapshot) in `region` (~6-10 s); open apps close on stop.
    fast_resume ("Keep open apps"): also save a memory snapshot on stop and resume from it (~3-8 s, open
    apps stay). Modal can't pin the region for those, so they run in US East, and they expire 7 days
    after the first snapshot of a chain."""
    spec = SIZES.get(size) or SIZES["s"]
    st = default_state()
    st.update(status="starting", step="Starting", call_id=call_id, size=size, started_at=time.time(),
              idle_min=idle_min, max_hours=max_hours, last_active_at=time.time(), fast_resume=fast_resume)
    t0 = time.time()

    # A start can wait long for a machine. Stop must work then too, so a thread listens until Windows is up.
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
            state_dict["win"] = dict(st)
        print(f"[win {time.time() - t0:5.1f}s] {st['status']}: {st['step']}", flush=True)

    def stop_early():
        while not up.wait(2):
            try:
                cmd = state_dict.get("win_cmd")
            except Exception:
                continue
            if isinstance(cmd, dict) and cmd.get("call_id") == call_id and cmd.get("action") != "anywhere":
                with lock:
                    aborted.set()
                    state_dict["win"] = default_state()
                    state_dict.pop("win_cmd", None)
                print("[win] stopped before Windows was ready", flush=True)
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

    def find_machine(app, kwargs):
        """The first free machine. In the region first. When that takes long the page asks if it may be anywhere, and
        a yes starts a second search next to the first one."""
        found: queue.Queue = queue.Queue()
        chosen = threading.Event()

        def look(where):
            while not (chosen.is_set() or aborted.is_set()):
                try:
                    new_sb = modal.Sandbox.create(app=app, **({"region": where} if where else {}), **kwargs)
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
                    print(f"[win] no machine in {where or 'any region'}: {e!r}", flush=True)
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
        publish(step=f"Waiting for a Windows machine{f' ({region})' if region else ''}")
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
                cmd = state_dict.get("win_cmd") if asked else None
                if isinstance(cmd, dict) and cmd.get("action") == "anywhere" and cmd.get("call_id") == call_id:
                    wide = True
                    state_dict.pop("win_cmd", None)
                    publish(step="Waiting for a Windows machine", ask=False)
                    start(None)
                continue
            late_wait.set()
            if isinstance(new_sb, Exception):
                raise new_sb
            publish(ask=False)
            return got(new_sb)

    publish(step="Starting")
    old_cmd = state_dict.get("win_cmd")
    if isinstance(old_cmd, dict) and old_cmd.get("call_id") != call_id:
        state_dict.pop("win_cmd", None)
    threading.Thread(target=stop_early, daemon=True).start()

    creds = state_dict.get("win_creds")
    if not isinstance(creds, dict) or not creds.get("vnc_pw"):
        creds = new_creds()
        state_dict["win_creds"] = creds

    disk = state_dict.get("win_disk")
    disk = disk if isinstance(disk, dict) and disk.get("image_id") else None
    mem_ok = bool(
        fast_resume and disk and disk.get("mem_id") and disk.get("mem_size") == size
        and int(disk.get("setup_version") or 0) >= SETUP_VERSION  # a resumed Windows gets no new setup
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
            publish(step="Resuming Windows")
            try:
                sb = got(modal.Sandbox._experimental_from_snapshot(modal.SandboxSnapshot.from_id(disk["mem_id"])))
                sb.tunnels(timeout=90)  # fails fast if the restored sandbox died
                resumed = True
                chain_base = disk.get("mem_base") or ""
            except Exception as e:
                if aborted.is_set():
                    raise Aborted from e
                print(f"[win] memory snapshot restore failed, booting the disk: {e!r}", flush=True)
                end_sandbox(sb)
                sb = None
                disk = {k: v for k, v in disk.items() if not k.startswith("mem_")}
                state_dict["win_disk"] = disk
                publish(step="Booting saved disk")
        if sb is None:
            # No saved files: a clean Windows that has the viewer already, or Modal's own at the very first start.
            base = state_dict.get("win_base")
            base = base["image_id"] if isinstance(base, dict) and base.get("setup_version") == SETUP_VERSION else ""
            chain_base = disk["image_id"] if disk else base
            image = modal.Image.from_id(chain_base) if chain_base else modal.Image.from_name(BASE_IMAGE)
            kwargs = dict(
                image=image, cpu=(spec["cpu_min"], spec["cpu"]), memory=spec["memory"],
                # The watcher enforces max_hours; these are backstops if it ever dies. Restored snapshots
                # keep these values, so they are fixed (Modal's idle limit counts tunnel use and execs).
                timeout=24 * 3600, idle_timeout=2 * 3600,
                encrypted_ports=[VNC_PORT], unencrypted_ports=[RDP_PORT],
            )
            if fast_resume and keep_disk:
                publish(step="Waiting for a Windows machine")
                sb = got(modal.Sandbox.create(app=app, _experimental_enable_snapshot=True, **kwargs))
            else:
                sb = find_machine(app, kwargs)
        publish(sandbox_id=sb.object_id, step="Resuming Windows" if resumed else "Booting saved disk" if disk else "Booting Windows")

        needs_setup = not disk or int(disk.get("setup_version") or 0) < SETUP_VERSION
        if not resumed and (needs_setup or creds.get("set_on") != (disk or {}).get("image_id")):
            # Fresh Windows (or new passwords): install the viewer, turn on RDP, set passwords.
            publish(step="Setting up remote desktop")
            p = sb.exec("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                        setup_ps(creds), timeout=600)
            out = p.stdout.read()
            p.wait()
            print(out, flush=True)

        tun = sb.tunnels()
        vnc = list(tun[VNC_PORT].tls_socket)
        rdp = list(tun[RDP_PORT].tcp_socket)
        publish(vnc=vnc, rdp=rdp, step="Waiting for the desktop")
        deadline = time.time() + 180
        while not _vnc_greets(*vnc):
            if time.time() > deadline:
                raise RuntimeError("VNC did not start in 3 min")
            time.sleep(1)
        try:
            p = sb.exec("cmd", "/c", "echo %MODAL_REGION%", timeout=30)
            st["where"] = p.stdout.read().strip() or None
            p.wait()
        except Exception:
            pass
        up.set()  # from here on _watch looks for a stop
        if needs_setup and not resumed and (keep_disk or not chain_base):
            # Save the disk right away, so the next boot skips the install even if this session crashes.
            publish(step="Saving disk")
            if keep_disk:
                image_id = _save_disk(state_dict, sb, chain_base=chain_base if fast_resume else None)
            else:
                image_id = sb.snapshot_filesystem(timeout=900, ttl=None).object_id
            if not disk and not chain_base:
                old_base = state_dict.get("win_base")
                state_dict["win_base"] = {"image_id": image_id, "setup_version": SETUP_VERSION}
                if isinstance(old_base, dict):
                    delete_image(old_base["image_id"])
        publish(status="running", step="Running", ready_at=time.time(), last_active_at=time.time())

        reason = _watch(state_dict, sb, st, publish, idle_min, max_hours)
        if sb.poll() is not None:
            publish(status="stopped", step="Windows stopped",
                    error=None if reason == "stop" else "Windows ended on its own (Modal limit or crash).")
            return dict(st)

        cmd = state_dict.get("win_cmd") or {}
        if keep_disk and not (isinstance(cmd, dict) and cmd.get("discard")):
            publish(status="saving", step="Saving disk")
            _save_disk(state_dict, sb, chain_base=chain_base if fast_resume else None)
            if fast_resume:
                publish(step="Saving memory")
                _save_memory(state_dict, sb, size, chain_base, inherited=resumed)
        publish(step="Stopping")
    except Exception as e:
        if not aborted.is_set():
            print(f"win_session error: {e!r}", flush=True)
        publish(status="error", step="Failed", error=str(e)[:300])
    finally:
        up.set()
        for x in made:
            end_sandbox(x)
        if not aborted.is_set():
            state_dict.pop("win_cmd", None)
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


def _watch(state_dict, sb, st, publish, idle_min, max_hours) -> str:
    started = time.time()
    last_rdp_check = 0.0
    while True:
        time.sleep(5)
        if sb.poll() is not None:
            return "ended"
        cmd = state_dict.get("win_cmd")
        if isinstance(cmd, dict) and cmd.get("action") == "stop":
            return "stop"
        now = time.time()
        if now - started > max_hours * 3600:
            print("time limit reached", flush=True)
            return "limit"
        viewer = state_dict.get("win_viewer_at") or 0
        active = now - float(viewer) < 45
        if not active and now - last_rdp_check > 30:
            last_rdp_check = now
            active = _rdp_in_use(sb)
        if active:
            if now - st["last_active_at"] > 25:
                publish(last_active_at=now)
        elif idle_min > 0 and now - st["last_active_at"] > idle_min * 60:
            print("idle limit reached", flush=True)
            return "idle"


def _save_disk(state_dict, sb, chain_base: str | None) -> str:
    """Durable save: a filesystem snapshot (kept until replaced; it does not need older images).

    chain_base: image the memory-snapshot chain booted from, or None when this save ends the chain.
    Memory snapshots break if that image is deleted, so it is kept while the chain lives.
    """
    old = state_dict.get("win_disk")
    old = old if isinstance(old, dict) else {}
    img = sb.snapshot_filesystem(timeout=900, ttl=None)
    new = {"image_id": img.object_id, "saved_at": time.time(), "setup_version": SETUP_VERSION}
    if chain_base is not None:
        new.update({k: v for k, v in old.items() if k.startswith("mem_")})
    state_dict["win_disk"] = new
    creds = state_dict.get("win_creds")
    if isinstance(creds, dict):
        state_dict["win_creds"] = {**creds, "set_on": img.object_id}
    for image_id in {old.get("image_id"), old.get("mem_base")} - {img.object_id, chain_base, None, "", clean_image(state_dict.get("win_base"))}:
        delete_image(image_id)
    return img.object_id


def _save_memory(state_dict, sb, size: str, chain_base: str, inherited: bool) -> None:
    """Fast-resume save: a memory snapshot (expires 7 days after the first one of its chain). Ends the sandbox."""
    disk = state_dict.get("win_disk") or {}
    try:
        snap = sb._experimental_snapshot()
    except Exception as e:
        print(f"[win] memory snapshot failed (next start boots the disk): {e!r}", flush=True)
        state_dict["win_disk"] = {k: v for k, v in disk.items() if not k.startswith("mem_")}
        if chain_base not in ("", disk.get("image_id"), clean_image(state_dict.get("win_base"))):
            delete_image(chain_base)
        return
    expires = float(disk.get("mem_expires") or 0) if inherited else time.time() + 7 * 24 * 3600
    old_base = disk.get("mem_base")
    state_dict["win_disk"] = {**disk, "mem_id": snap.object_id, "mem_size": size, "mem_expires": expires,
                              "mem_saved_at": time.time(), "mem_base": chain_base}
    if old_base and old_base not in (chain_base, disk.get("image_id"), clean_image(state_dict.get("win_base"))):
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
