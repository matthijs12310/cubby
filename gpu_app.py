"""Modal Cloud Gaming — GPU host app.

Runs Steam + patched DXVK headless NV12 + NVENC H.264 streamer inside a Modal GPU container.
Built and deployed automatically in the background by `dash_app.py:build_gpu` (or manually via
`modal deploy gpu_app.py`).
"""

import json
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent

APP_NAME = os.environ.get("MODAL_GPU_APP_NAME", "modal-cloud-gaming-gpu")
VOLUME_NAME = os.environ.get("MODAL_VOLUME_NAME", "cloud-gaming-data")
SECRET_NAME = os.environ.get("MODAL_SECRET_NAME", "cloud-gaming-auth")
DICT_NAME = os.environ.get("MODAL_DICT_NAME", "cloud-gaming-state")
MODAL_GPU = os.environ.get("MODAL_GPU", "A10")
_raw_region = os.environ.get("MODAL_REGION", "eu").strip().lower()
MODAL_REGION = None if _raw_region in ("", "any", "auto") else _raw_region

app = modal.App(APP_NAME)
if modal.is_local():
    # New Volumes are v2 (faster commits, writes only changed blocks, no file limit).
    # An existing Volume is kept as it is (v1 Volumes still work).
    modal.Volume.objects.create(VOLUME_NAME, version=2, allow_existing=True)
vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)
state_dict = modal.Dict.from_name(DICT_NAME, create_if_missing=True)
auth_secret = modal.Secret.from_name(SECRET_NAME)

gpu_image = (
    modal.Image.debian_slim()
    .apt_install("openssh-server", "ffmpeg")
    .uv_pip_install("fastapi", "uvicorn[standard]", "av", "numpy")
    .run_commands("mkdir -p /run/sshd")
    .add_local_file(str(ROOT / "gpu" / "setup_image.sh"), "/opt/host/setup_image.sh", copy=True)
    .add_local_file(str(ROOT / "gpu" / "dxvk_headless.patch"), "/opt/host/dxvk_headless.patch", copy=True)
    .add_local_file(str(ROOT / "gpu" / "ring_painter.c"), "/opt/host/ring_painter.c", copy=True)
    .run_commands("bash /opt/host/setup_image.sh")
    # Runtime layer after expensive build layer so edits skip image rebuilds.
    .add_local_file(str(ROOT / "gpu" / "entrypoint.sh"), "/opt/host/entrypoint.sh", copy=True)
    .add_local_file(str(ROOT / "gpu" / "stream_server.py"), "/opt/stream/stream_server.py", copy=True)
    .add_local_file(str(ROOT / "gpu" / "xinput_shm.c"), "/opt/host/xinput_shm.c", copy=True)
    .add_local_file(str(ROOT / "gpu" / "steam_gamepad_sdl3.c"), "/opt/host/steam_gamepad_sdl3.c", copy=True)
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


def _detect_geoip_region() -> str | None:
    """1-time boot GeoIP lookup returning 'City, CC' (e.g. 'Frankfurt, DE')."""
    for url, city_key, country_key in (
        ("https://ipinfo.io/json", "city", "country"),
        ("http://ip-api.com/json/?fields=city,countryCode", "city", "countryCode"),
    ):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ModalCloudGaming/0.1"})
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            city = str(data.get(city_key) or "").strip()
            country = str(data.get(country_key) or "").strip()
            if city and country:
                return f"{city}, {country}"
            if country:
                return country
        except Exception:
            continue
    return None


def _configure_sshd(ssh_pub_key: str) -> None:
    cfg_path = Path("/etc/ssh/sshd_config")
    if cfg_path.is_file():
        txt = cfg_path.read_text(encoding="utf-8", errors="replace")
        for key, val in (
            ("PasswordAuthentication", "no"),
            ("KbdInteractiveAuthentication", "no"),
            ("PubkeyAuthentication", "yes"),
            ("PermitRootLogin", "prohibit-password"),
        ):
            pat = rf"(?m)^#?\s*{key}\s+.*$"
            line = f"{key} {val}"
            if re.search(pat, txt):
                txt = re.sub(pat, line, txt)
            else:
                txt += f"\n{line}\n"
        cfg_path.write_text(txt, encoding="utf-8")

    ssh_dir = Path("/root/.ssh")
    ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(ssh_dir, 0o700)
    auth_keys = ssh_dir / "authorized_keys"
    if ssh_pub_key:
        auth_keys.write_text(ssh_pub_key.strip() + "\n", encoding="utf-8")
        os.chmod(auth_keys, 0o600)
    elif auth_keys.exists():
        auth_keys.unlink()


def _wait_local_health(timeout_s: float = 90.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000/healthz", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(1.5)
    return False


@app.function(
    image=gpu_image,
    timeout=36000,
    gpu=MODAL_GPU,
    region=MODAL_REGION,
    volumes={"/persist": vol},
    secrets=[auth_secret],
)
def gpu_host():
    call_id = modal.current_function_call_id()
    stream_token = secrets.token_urlsafe(32)
    os.environ["STREAM_TOKEN"] = stream_token

    ssh_pub_key = os.environ.get("SSH_PUBLIC_KEY", "").strip()
    _configure_sshd(ssh_pub_key)

    # Always start sshd before entrypoint.sh so SSH stays available for troubleshooting.
    subprocess.Popen(["/usr/sbin/sshd", "-D", "-e"])
    subprocess.Popen(["bash", "/opt/host/entrypoint.sh"])

    def _commit_loop():
        while True:
            time.sleep(20)
            try:
                vol.commit()
            except Exception as e:
                print(f"volume commit failed: {e}", flush=True)

    threading.Thread(target=_commit_loop, daemon=True).start()

    try:
        with modal.forward(port=22, unencrypted=True) as ssh_tunnel, modal.forward(8000) as web_tunnel:
            hostname, port = ssh_tunnel.tcp_socket
            stream_url = str(web_tunnel.url).rstrip("/")
            ws_url = re.sub(r"^http", "ws", stream_url, count=1) + "/ws"
            ssh_cmd = f"ssh -p {port} root@{hostname}" if ssh_pub_key else None
            region_label = _detect_geoip_region()

            print(f"STREAM_URL={stream_url}", flush=True)
            if region_label:
                print(f"REGION={region_label}", flush=True)
            if ssh_cmd:
                print(f"ssh into container using: {ssh_cmd}", flush=True)

            sess = {
                "status": "starting",
                "call_id": call_id,
                "gpu": MODAL_GPU,
                "region": region_label,
                "stream_url": stream_url,
                "ws_url": ws_url,
                "stream_token": stream_token,
                "ssh_cmd": ssh_cmd,
                "stream_ready": False,
                "step": "Waiting for streamer (port 8000)...",
                "error": None,
                "started_at": time.time(),
            }
            state_dict["session"] = sess

            if _wait_local_health(timeout_s=90.0):
                sess["status"] = "running"
                sess["stream_ready"] = True
                sess["step"] = "Ready"
                state_dict["session"] = sess
            else:
                sess["status"] = "error"
                sess["step"] = "Streamer failed to start"
                sess["error"] = "Timed out waiting for port 8000 /healthz"
                state_dict["session"] = sess

            time.sleep(36000)
    finally:
        try:
            cur = state_dict.get("session") or {}
            if not call_id or cur.get("call_id") in (None, call_id):
                state_dict["session"] = _default_session()
        except Exception:
            pass
