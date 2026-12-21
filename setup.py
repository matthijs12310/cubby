#!/usr/bin/env python3
"""One-command setup for Cubby (deploys to your own Modal account and prints your dashboard URL)."""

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


# ── Prompts ──────────────────────────────────────────────────────────────────


def ask(label: str, default: str, cli_value: str | None = None, hint: str | None = None) -> str:
    if cli_value:
        _settle(label, cli_value)
        return cli_value
    shown = hint or default
    val = input(f"  {dim('?')} {label} {dim(f'({shown})')} {dim(ARROW)} ").strip() or default
    _settle(label, val, up=1)
    return val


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


# ── Main ─────────────────────────────────────────────────────────────────────


def main() -> None:
    ap = argparse.ArgumentParser(description="Configure and deploy Cubby to your own Modal account.")
    ap.add_argument("--app", default=None, help="Dashboard app name (default: modal-cloud-gaming)")
    ap.add_argument("--region", default=None, help="Broad region (eu, us, ap, any; default: eu)")
    ap.add_argument("--volume", default=None, help="Modal Volume for the servers (default: cloud-gaming-servers)")
    ap.add_argument("--secret", default=None, help="Dashboard auth secret name (default: cloud-gaming-auth)")
    ap.add_argument("--dict", dest="dict_name", default=None, help="Modal Dict name (default: cloud-gaming-state)")
    ap.add_argument("--no-deploy", action="store_true", help="Create the secret only; do not deploy")
    args = ap.parse_args()

    if not os.environ.get("MCG_BOOTSTRAPPED"):  # install.sh / install.ps1 already printed the header
        print(f"\n  {green(LOGO)} {bold('Cubby')}\n")

    modal_cmd = find_modal()
    ensure_modal_auth(modal_cmd)
    print()

    app_name = ask("App name", "modal-cloud-gaming", args.app or os.environ.get("MODAL_APP_NAME"))
    region = ask("Region", "eu", args.region or os.environ.get("MODAL_REGION"), hint="eu · us · ap · any")
    volume_name = args.volume or os.environ.get("MODAL_SERVERS_VOLUME") or "cloud-gaming-servers"
    secret_name = args.secret or os.environ.get("MODAL_SECRET_NAME") or "cloud-gaming-auth"
    dict_name = args.dict_name or os.environ.get("MODAL_DICT_NAME") or "cloud-gaming-state"

    salt_hex, hash_hex = ask_passphrase()
    session_secret = secrets.token_hex(32)
    print()

    if region.lower() not in VALID_REGIONS:
        print(f"  {dim(f'Note: {region} is a narrow region and may cost more.')}\n")

    auth_args = [
        *modal_cmd, "secret", "create", "--force", secret_name,
        f"DASH_PASS_SALT={salt_hex}",
        f"DASH_PASS_HASH={hash_hex}",
        f"SESSION_SECRET={session_secret}",
    ]
    step("Saving password", [auth_args], log_name="secrets", redact=(salt_hex, hash_hex, session_secret))

    if args.no_deploy:
        print(f"\n  {dim('Deploy skipped.')}\n")
        return

    env = {
        **os.environ,
        "MODAL_APP_NAME": app_name,
        "MODAL_REGION": region,
        "MODAL_SERVERS_VOLUME": volume_name,
        "MODAL_SECRET_NAME": secret_name,
        "MODAL_DICT_NAME": dict_name,
    }
    output = step(
        "Deploying dashboard",
        [[*modal_cmd, "deploy", str(ROOT / "dash_app.py")]],
        log_name="deploy",
        cwd=str(ROOT),
        env=env,
    ) or ""

    m = re.search(r"(https://[a-zA-Z0-9._-]+\.modal\.run)", _strip_ansi(output))
    if m:
        url = m.group(1)
    else:
        log_path = _write_log("deploy", output)
        url = dim(f"see {log_path}")
    print(f"\n  {bold('Dashboard')}  {green(url)}")
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        if ANSI:
            sys.stdout.write("\x1b[?25h")
        print(f"\n\n  {dim('Cancelled.')}\n")
        raise SystemExit(130)
