#!/usr/bin/env python3
"""One-command setup for Modal Cloud Gaming (deploys to your own Modal account).

Deploys the fast dashboard app (~10 s), prints your live HTTPS URL immediately,
and spawns the first-time GPU image build (~4-5 min) in Modal's cloud.
"""

import argparse
import getpass
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "logs"
VALID_GPUS = ("A10", "T4", "L4", "L40S", "RTX-PRO-6000")
VALID_REGIONS = ("eu", "us", "ap", "any")


# ── Terminal styling ─────────────────────────────────────────────────────────


def _enable_ansi() -> bool:
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        try:
            import ctypes

            k32 = ctypes.windll.kernel32
            handle = k32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if not k32.GetConsoleMode(handle, ctypes.byref(mode)):
                return False
            k32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        except Exception:
            return False
    return True


ANSI = _enable_ansi()
UNI = "utf" in (getattr(sys.stdout, "encoding", "") or "").lower()


def _style(code: str):
    return (lambda s: f"\x1b[{code}m{s}\x1b[0m") if ANSI else (lambda s: str(s))


green = _style("38;5;78")
red = _style("38;5;203")
dim = _style("2")
bold = _style("1")

TICK = "✓" if UNI else "+"
CROSS = "✗" if UNI else "x"
LOGO = "◆" if UNI else "*"
ARROW = "›" if UNI else ">"
FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏") if UNI else ("|", "/", "-", "\\")
LABEL_W = 22
FIELD_W = 11


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text or "")


def _settle(label: str, value: str, up: int = 0) -> None:
    """Replace the last `up` prompt lines with one tidy summary line."""
    if not ANSI:
        return
    if up:
        sys.stdout.write(f"\x1b[{up}A\r\x1b[J")
    print(f"  {green(TICK)} {dim(f'{label:<{FIELD_W}}')}{value}")


def _write_log(name: str, text: str) -> Path | None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = LOG_DIR / f"{name}.log"
        path.write_text(text, encoding="utf-8", errors="replace")
        return path
    except OSError:
        return None


def step(
    label: str,
    cmds: list[list[str]],
    *,
    log_name: str,
    cwd: str | None = None,
    env: dict | None = None,
    redact: tuple[str, ...] = (),
    fatal: bool = True,
) -> str | None:
    """Run commands quietly behind one spinner line.

    On error: print the last lines + log path and exit (or return None if not fatal).
    """
    t0 = time.monotonic()
    done = threading.Event()
    spinner = None

    def _spin() -> None:
        i = 0
        while not done.wait(0.08):
            el = time.monotonic() - t0
            sys.stdout.write(f"\r\x1b[2K  {green(FRAMES[i % len(FRAMES)])} {label:<{LABEL_W}}{dim(f'{el:.0f}s')}")
            sys.stdout.flush()
            i += 1

    if ANSI:
        sys.stdout.write("\x1b[?25l")
        spinner = threading.Thread(target=_spin, daemon=True)
        spinner.start()

    parts: list[str] = []
    rc = 0
    try:
        for cmd in cmds:
            res = subprocess.run(
                cmd,
                cwd=cwd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            parts.append(res.stdout or "")
            if res.returncode != 0:
                rc = res.returncode
                break
    finally:
        done.set()
        if spinner is not None:
            spinner.join()
            sys.stdout.write("\r\x1b[2K\x1b[?25h")
            sys.stdout.flush()

    output = "".join(parts)
    for value in redact:
        if value:
            output = output.replace(value, "***")
    elapsed = time.monotonic() - t0

    if rc == 0:
        print(f"  {green(TICK)} {label:<{LABEL_W}}{dim(f'{elapsed:.1f}s')}")
        return output
    if not fatal:
        return None

    log_path = _write_log(log_name, output)
    print(f"  {red(CROSS)} {label}\n")
    tail = [ln.rstrip() for ln in _strip_ansi(output).splitlines() if ln.strip()][-12:]
    for ln in tail:
        print(f"    {ln}")
    if log_path:
        print(f"\n    {dim('Full log:')} {log_path}")
    print()
    raise SystemExit(rc or 1)


def fail(msg: str) -> None:
    raise SystemExit(f"\n  {red(CROSS)} {msg}\n")


# ── Modal helpers ────────────────────────────────────────────────────────────


def find_modal() -> list[str]:
    found = shutil.which("modal")
    if found:
        return [found]
    for candidate in (Path.home() / ".local" / "bin" / "modal", Path.home() / ".local" / "bin" / "modal.exe"):
        if candidate.is_file():
            return [str(candidate)]
    probe = subprocess.run([sys.executable, "-m", "modal", "--version"], capture_output=True, text=True)
    if probe.returncode == 0:
        return [sys.executable, "-m", "modal"]
    fail("Modal not found. Install it with: uv sync (or: pip install modal)")
    return []


def ensure_modal_auth(modal_cmd: list[str]) -> None:
    if step("Checking Modal login", [[*modal_cmd, "app", "list", "--json"]], log_name="login", fatal=False) is not None:
        return
    print(f"  {dim('Not signed in. Starting modal setup...')}\n")
    if subprocess.run([*modal_cmd, "setup"]).returncode != 0:
        fail("Modal sign-in failed. Try: uv run modal setup")
    print()


def read_modal_toml_token() -> tuple[str, str]:
    """Read active profile token_id/token_secret from ~/.modal.toml (zero user copy-paste)."""
    cfg_path = Path.home() / ".modal.toml"
    if not cfg_path.is_file():
        fail("~/.modal.toml not found. Run `uv run modal setup` first.")

    want_profile = os.environ.get("MODAL_PROFILE", "").strip()
    data: dict = {}
    try:
        import tomllib

        data = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        # Lightweight fallback for Python < 3.11.
        cur = None
        for line in cfg_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            m_sec = re.match(r"^\[([^\]]+)\]$", s)
            if m_sec:
                cur = m_sec.group(1).strip()
                data[cur] = {}
                continue
            if cur and "=" in s:
                k, v = s.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                data[cur][k] = True if v.lower() == "true" else (False if v.lower() == "false" else v)

    prof = None
    if want_profile and isinstance(data.get(want_profile), dict):
        prof = data[want_profile]
    else:
        for v in data.values():
            if isinstance(v, dict) and v.get("active") is True:
                prof = v
                break
        if prof is None:
            for v in data.values():
                if isinstance(v, dict) and v.get("token_id") and v.get("token_secret"):
                    prof = v
                    break

    if not prof or not prof.get("token_id") or not prof.get("token_secret"):
        fail("Could not read token_id/token_secret from ~/.modal.toml.")
    return str(prof["token_id"]), str(prof["token_secret"])


def check_gpu_graphics(app_name: str, env: dict) -> str:
    """Run the dashboard's ~30 s GPU probe. Returns ok, blocked or unknown (unknown: build anyway)."""
    code = (
        "import modal, sys\n"
        "c = modal.Function.from_name(sys.argv[1], 'gpu_probe').spawn()\n"
        "try:\n"
        "    r = c.get(timeout=300)\n"
        "except Exception as e:\n"
        "    c.cancel()\n"
        "    print('GPU_GRAPHICS=unknown', str(e)[:120])\n"
        "else:\n"
        "    print('GPU_GRAPHICS=' + ('ok' if r.get('ok') else 'blocked'), r.get('detail', ''))\n"
    )
    out = step("Checking GPU support", [[sys.executable, "-c", code, app_name]], log_name="gpu-check", env=env, fatal=False)
    m = re.search(r"GPU_GRAPHICS=(ok|blocked|unknown)", out or "")
    return m.group(1) if m else "unknown"


# ── Prompts ──────────────────────────────────────────────────────────────────


def ask(label: str, default: str, cli_value: str | None = None, hint: str | None = None) -> str:
    if cli_value:
        _settle(label, cli_value)
        return cli_value
    shown = hint or default
    val = input(f"  {dim('?')} {label} {dim(f'({shown})')} {dim(ARROW)} ").strip() or default
    _settle(label, val, up=1)
    return val


def ask_gpu(cli_value: str | None) -> str:
    if cli_value:
        _settle("GPU", cli_value)
        return cli_value
    up = 0
    while True:
        val = input(f"  {dim('?')} GPU {dim('(A10)')} {dim(ARROW)} ").strip() or "A10"
        up += 1
        match = next((g for g in VALID_GPUS if g.lower() == val.lower()), None)
        if match:
            _settle("GPU", match, up=up)
            return match
        print(f"    {red(' · '.join(VALID_GPUS))}")
        up += 1


def ask_passphrase() -> tuple[str, str]:
    up = 0
    while True:
        pw1 = getpass.getpass("  ? Passphrase > ")
        up += 1
        if len(pw1) < 8:
            print(f"    {red('Use 8 or more characters.')}")
            up += 1
            continue
        pw2 = getpass.getpass("  ? Confirm > ")
        up += 1
        if pw1 != pw2:
            print(f"    {red('No match. Try again.')}")
            up += 1
            continue
        salt = os.urandom(16)
        digest = hashlib.scrypt(pw1.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        _settle("Passphrase", "•" * 8 if UNI else "********", up=up)
        return salt.hex(), digest.hex()


def ask_ssh_key(cli_path: str | None) -> str:
    if cli_path is not None:
        if cli_path.lower() in ("none", "skip", ""):
            _settle("SSH key", dim("skipped"))
            return ""
        p = Path(cli_path).expanduser()
        if not p.is_file():
            fail(f"SSH public key not found: {p}")
        _settle("SSH key", p.name)
        return p.read_text(encoding="utf-8").strip()

    default_key = next(
        (Path.home() / ".ssh" / n for n in ("id_ed25519.pub", "id_rsa.pub", "id_ecdsa.pub")
         if (Path.home() / ".ssh" / n).is_file()),
        None,
    )
    hint = f"{default_key.name} · none" if default_key else "path · Enter to skip"
    raw = input(f"  {dim('?')} SSH key {dim(f'({hint})')} {dim(ARROW)} ").strip()

    target = None if raw.lower() in ("none", "skip") else (Path(raw).expanduser() if raw else default_key)
    if target and target.is_file():
        _settle("SSH key", target.name, up=1)
        return target.read_text(encoding="utf-8").strip()
    _settle("SSH key", dim("skipped" if not target else f"{target.name} not found, skipped"), up=1)
    return ""


# ── Main ─────────────────────────────────────────────────────────────────────


def main() -> None:
    ap = argparse.ArgumentParser(description="Configure and deploy Modal Cloud Gaming to your own Modal account.")
    ap.add_argument("--app", default=None, help="Dashboard app name (default: modal-cloud-gaming)")
    ap.add_argument("--gpu-app", default=None, help="GPU app name (default: <app>-gpu)")
    ap.add_argument("--gpu", default=None, help=f"GPU type ({', '.join(VALID_GPUS)}; default: A10)")
    ap.add_argument("--region", default=None, help="Broad region (eu, us, ap, any; default: eu)")
    ap.add_argument("--volume", default=None, help="Modal Volume name (default: cloud-gaming-data)")
    ap.add_argument("--secret", default=None, help="Dashboard auth secret name (default: cloud-gaming-auth)")
    ap.add_argument("--builder-secret", default=None, help="Cloud builder secret name (default: cloud-gaming-builder)")
    ap.add_argument("--dict", dest="dict_name", default=None, help="Modal Dict name (default: cloud-gaming-state)")
    ap.add_argument("--ssh-key", default=None, help="Path to SSH public key, or 'none' to skip")
    ap.add_argument("--no-deploy", action="store_true", help="Create secrets only; do not deploy")
    ap.add_argument("--no-build", action="store_true", help="Deploy dashboard only; skip spawning GPU image build")
    ap.add_argument(
        "--cloud-gaming", choices=("auto", "on", "off"), default=None,
        help="auto: build the GPU app only if this workspace allows GPU graphics (default); on: always; off: never",
    )
    args = ap.parse_args()

    if not os.environ.get("MCG_BOOTSTRAPPED"):  # install.sh / install.ps1 already printed the header
        print(f"\n  {green(LOGO)} {bold('Modal Cloud Gaming')}\n")

    modal_cmd = find_modal()
    ensure_modal_auth(modal_cmd)
    token_id, token_secret = read_modal_toml_token()
    print()

    app_name = ask("App name", "modal-cloud-gaming", args.app or os.environ.get("MODAL_APP_NAME"))
    gpu_app_name = args.gpu_app or os.environ.get("MODAL_GPU_APP_NAME") or f"{app_name}-gpu"
    gpu = ask_gpu(args.gpu or os.environ.get("MODAL_GPU"))
    region = ask("Region", "eu", args.region or os.environ.get("MODAL_REGION"), hint="eu · us · ap · any")
    volume_name = ask("Volume", "cloud-gaming-data", args.volume or os.environ.get("MODAL_VOLUME_NAME"))
    secret_name = args.secret or os.environ.get("MODAL_SECRET_NAME") or "cloud-gaming-auth"
    builder_secret_name = args.builder_secret or os.environ.get("MODAL_BUILDER_SECRET_NAME") or "cloud-gaming-builder"
    dict_name = args.dict_name or os.environ.get("MODAL_DICT_NAME") or "cloud-gaming-state"
    cloud_gaming = (args.cloud_gaming or os.environ.get("MODAL_CLOUD_GAMING") or "auto").strip().lower()
    if cloud_gaming not in ("auto", "on", "off"):
        fail("--cloud-gaming must be auto, on or off")

    salt_hex, hash_hex = ask_passphrase()
    session_secret = secrets.token_hex(32)
    ssh_pub_key = ask_ssh_key(args.ssh_key)
    print()

    if region.lower() not in VALID_REGIONS:
        print(f"  {dim(f'Note: {region} is a narrow region and may cost more.')}\n")

    auth_args = [
        *modal_cmd, "secret", "create", "--force", secret_name,
        f"DASH_PASS_SALT={salt_hex}",
        f"DASH_PASS_HASH={hash_hex}",
        f"SESSION_SECRET={session_secret}",
    ]
    if ssh_pub_key:
        auth_args.append(f"SSH_PUBLIC_KEY={ssh_pub_key}")
    builder_args = [
        *modal_cmd, "secret", "create", "--force", builder_secret_name,
        f"MODAL_TOKEN_ID={token_id}",
        f"MODAL_TOKEN_SECRET={token_secret}",
    ]
    step(
        "Saving secrets",
        [auth_args, builder_args],
        log_name="secrets",
        redact=(salt_hex, hash_hex, session_secret, token_id, token_secret),
    )

    if args.no_deploy:
        print(f"\n  {dim('Deploy skipped.')}\n")
        return

    env = {
        **os.environ,
        "MODAL_APP_NAME": app_name,
        "MODAL_GPU_APP_NAME": gpu_app_name,
        "MODAL_GPU": gpu,
        "MODAL_REGION": region,
        "MODAL_VOLUME_NAME": volume_name,
        "MODAL_SECRET_NAME": secret_name,
        "MODAL_BUILDER_SECRET_NAME": builder_secret_name,
        "MODAL_DICT_NAME": dict_name,
        "MODAL_CLOUD_GAMING": cloud_gaming,
    }
    output = step(
        "Deploying dashboard",
        [[*modal_cmd, "deploy", str(ROOT / "dash_app.py")]],
        log_name="deploy",
        cwd=str(ROOT),
        env=env,
    ) or ""

    hold_msg = ""
    if not args.no_build and cloud_gaming == "off":
        hold_msg = "Cloud gaming is off. GPU build skipped."
    elif not args.no_build and cloud_gaming == "auto":
        graphics = check_gpu_graphics(app_name, env)
        if graphics == "blocked":
            hold_msg = ("Cloud gaming is on hold: Modal gives this workspace compute-only GPUs.\n"
                        "  GPU build skipped. The dashboard can check again later.")
    build = not args.no_build and not hold_msg

    if build:
        spawn_code = (
            "import modal, sys; "
            "fn = modal.Function.from_name(sys.argv[1], 'build_gpu'); "
            "c = fn.spawn(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7]); "
            "print('BUILD_CALL_ID=' + c.object_id)"
        )
        step(
            "Starting GPU build",
            [[sys.executable, "-c", spawn_code, app_name, gpu_app_name, gpu, region, volume_name, secret_name, dict_name]],
            log_name="build",
            env=env,
        )

    m = re.search(r"(https://[a-zA-Z0-9._-]+\.modal\.run)", _strip_ansi(output))
    if m:
        url = m.group(1)
    else:
        log_path = _write_log("deploy", output)
        url = dim(f"see {log_path}")
    print(f"\n  {bold('Dashboard')}  {green(url)}")
    if build:
        print(f"  {dim('GPU image builds in the cloud (~5 min). Safe to close.')}")
    elif hold_msg:
        print(f"  {dim(hold_msg)}")
    print(f"  {dim('Minecraft servers and the Windows VPS are in the dashboard sidebar.')}")
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        if ANSI:
            sys.stdout.write("\x1b[?25h")
        print(f"\n\n  {dim('Cancelled.')}\n")
        raise SystemExit(130)
