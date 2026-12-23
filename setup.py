"""Cubby setup: `python setup.py` opens a page that logs in to Modal and deploys Cubby there. Run it again to update.

It runs on your own computer, or in your own Google Cloud Shell (the link in the README), and only listens there.
The Modal login goes from Modal to that computer. Nobody else sees it.

It also runs behind the setup website (setup-site/). Then every visitor has an own machine that only lives for the setup,
and only the page that started it has the key.
"""

import hashlib
import hmac
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLOUD = os.environ.get("WEB_HOST", "")  # Google Cloud Shell: a port is at https://<port>-<this>, only for its user
PORT = int(os.environ.get("CUBBY_SETUP_PORT") or (8080 if CLOUD else 8765))
KEY = os.environ.pop("CUBBY_SETUP_KEY", "")  # setup website: the secret of the visitor
SITE = os.environ.pop("CUBBY_SETUP_SITE", "")  # setup website: its address, like https://example.com
APP = os.environ.get("MODAL_APP_NAME") or "modal-cloud-gaming"
SECRET = os.environ.get("MODAL_SECRET_NAME") or "cloud-gaming-auth"
DICT = os.environ.get("MODAL_DICT_NAME") or "cloud-gaming-state"
THEMES = ("", "ocean", "ember", "berry", "dracula", "tokyo", "catppuccin", "nord", "gruvbox", "black", "light", "sky")
REGIONS = ("eu", "us", "ap", "any", "us-west")
FILES = {"style.css": "text/css", "themes.css": "text/css", "cube.js": "text/javascript", "cubby.svg": "image/svg+xml",
         "words.txt": "text/plain", "setup.html": "text/html"}

# These do not count in a passphrase. As they are after "3" became "e" and so on.
EASY_WORDS = ("password", "passphrase", "wachtwoord", "minecraft", "cubby", "server", "gaming", "welcome", "welkom", "letmein",
              "iloveyou", "admin", "administrator", "football", "voetbal", "baseball", "princess", "sunshine", "monkey", "dragon",
              "master", "superman", "batman", "pokemon", "fortnite", "roblox", "secret", "geheim", "qwerty", "qwertyuiop", "azerty",
              "asdfghjkl", "asdfgh", "zxcvbnm", "zxcvbn", "abcdefghijklmnopqrstuvwxyz", "abcdef", "abc",
              *("0123456789".translate(str.maketrans("4310570", "aeiosto"))[start:end] for start in range(8) for end in range(start + 3, 11)))

# Runs `modal ...` without opening a browser itself: the page shows the link.
NO_BROWSER = """
import runpy, sys, webbrowser
def no(*a, **k): raise webbrowser.Error("the setup page shows the link")
webbrowser.get = no
sys.argv = ["modal"] + sys.argv[1:]
runpy.run_module("modal", run_name="__main__")
"""

# Who is logged in, and is Cubby there already? The name of its function tells the region.
LOOK = """
import json, sys, modal
from modal.exception import NotFoundError
app, secret, state = sys.argv[1:]
out = {"installed": False, "region": "", "url": "", "theme": "", "version": ""}
try:
    modal.Secret.from_name(secret).hydrate()
    out["installed"] = True
except NotFoundError:
    pass
for web, region in {"eu-west": "eu", "us-east": "us", "us-west": "us-west", "ap-south": "ap"}.items():
    try:
        f = modal.Function.from_name(app, f"cubby-{web}")
        f.hydrate()
        out.update(region=region, url=f.get_web_url() or "")
        break
    except NotFoundError:
        pass
try:
    saved = modal.Dict.from_name(state)
    out["theme"] = saved.get("theme") or ""
    out["version"] = saved.get("version") or ""
except NotFoundError:
    pass
print(json.dumps(out))
"""

SAVE_THEME = """
import sys, modal
modal.Dict.from_name(sys.argv[1], create_if_missing=True)["theme"] = sys.argv[2]
"""

SAVE_VERSION = """
import sys, modal
modal.Dict.from_name(sys.argv[1], create_if_missing=True)["version"] = sys.argv[2]
"""

# The Cubby that was on before this deploy. One from before 0.28.2 did not save its container.
OLD_CONTAINER = """
import sys, modal
now = modal.Dict.from_name(sys.argv[1], create_if_missing=True).get("dashboard") or {}
print(now["id"] if now and now["started"] < float(sys.argv[2]) else "")
"""

NEWEST = re.search(r'(?m)^version = "(.+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))[1]  # what we deploy

lock = threading.Lock()
state: dict = {"step": "look"}  # look, login, form, busy, done, error
login_proc: subprocess.Popen | None = None
theme = {"id": "", "error": ""}
theme_lock = threading.Lock()
LONGEST_WAIT = 45  # seconds, for the new Cubby to wake up. Then we show the link anyway
MOST_LOGINS = 20  # tries to get a login with a code


def set_state(**new) -> None:
    with lock:
        state.clear()
        state.update(new)


def plain(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


def problem_of(passphrase: str) -> str:
    """Why this passphrase is too easy, or "". People try the well-known ones first, with a number behind it."""
    if len(passphrase) < 10:
        return "Use 10 or more characters"
    rest = passphrase.lower().translate(str.maketrans("@4310$57", "aaeiosst"))
    for word in sorted(EASY_WORDS, key=len, reverse=True):
        rest = rest.replace(word, "")
    if len(rest) < 6 or len(set(rest)) < 5:
        return "This is too easy to guess"
    return ""


def auth_values(passphrase: str) -> list[str]:
    """What the dashboard needs to check the passphrase. The passphrase itself is not saved."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(passphrase.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return [f"DASH_PASS_SALT={salt.hex()}", f"DASH_PASS_HASH={digest.hex()}", f"SESSION_SECRET={secrets.token_hex(32)}"]


def popen(args: list[str], env: dict | None = None) -> subprocess.Popen:
    """Starts Python with these arguments. Everything it says comes back as plain lines."""
    return subprocess.Popen(
        [sys.executable, "-u", *args], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        env={**(env or os.environ), "COLUMNS": "500", "NO_COLOR": "1", "TERM": "dumb", "PYTHONIOENCODING": "utf-8"},
    )


def run(args: list[str]) -> tuple[int, str]:
    p = popen(args)
    out = p.communicate()[0]
    return p.returncode, plain(out)


def look() -> None:
    """Goes to the form when a Modal account is logged in, else to the login."""
    set_state(step="look")
    rc, out = run(["-m", "modal", "token", "info"])
    who = re.search(r"Workspace:\s*(\S+)", out)
    if rc or not who:
        return login()
    rc, out = run(["-c", LOOK, APP, SECRET, DICT])
    try:
        found = json.loads(out.strip().splitlines()[-1]) if rc == 0 else {}
    except (ValueError, IndexError):
        found = {}
    if not found:
        return set_state(step="error", text="Could not read your Modal account", log=tail(out), back="look")
    now = found.pop("theme", "")
    theme.update(id=now if now in THEMES else "", error="")
    # A Cubby from before 0.28.0 did not save its version. Then we don't know it, and it can be updated.
    is_newest = bool(found["installed"] and found["url"] and found["version"] and numbers(found["version"]) >= numbers(NEWEST))
    set_state(step="form", workspace=who[1], newest=NEWEST, is_newest=is_newest, **found)


def numbers(version: str) -> list[int]:
    return [int(number) for number in re.findall(r"\d+", version)]


def login() -> None:
    """Modal's own login: a link and a code. It waits until the user is done there."""
    global login_proc
    stop_login()
    set_state(step="look")
    # On a computer that is not your own the login is only needed now, so it ends by itself.
    hours = "1h" if KEY else "12h" if CLOUD else ""
    # Modal gives about 1 in 5 logins no code, but its page always asks for one. So we go on until there is a code.
    for _ in range(MOST_LOGINS):
        p = login_proc = popen(["-c", NO_BROWSER, "token", "new", *(["--expires-in", hours] if hours else [])])
        said, had_no_code = _show_login(p)
        if login_proc is not p:
            return  # another login was started
        if not had_no_code:
            break
    login_proc = None
    if p.wait() == 0:
        return look()
    set_state(step="error", text="The login did not work", log=tail("\n".join(said)), back="login")


def _show_login(p: subprocess.Popen) -> tuple[list[str], bool]:
    """Shows the link and the code, and reads until the login ends. Gives what Modal said, and if it had no code."""
    url, code, said = "", "", []

    def stop_without_code() -> None:
        if not code:
            p.kill()

    for line in p.stdout:
        line = plain(line).strip()
        said.append(line)
        if m := re.search(r"https://modal\.com/token-flow/\S+", line):
            url = m[0]
            timer = threading.Timer(1, stop_without_code)  # the code comes right after the link, or not at all
            timer.daemon = True
            timer.start()
        elif url and not code and (m := re.search(r"Enter this code:\s*(\S+)", line)):
            code = m[1]
            if login_proc is p:
                set_state(step="login", url=url, code=code)
    return said, bool(url and not code)


def stop_login() -> None:
    global login_proc
    p, login_proc = login_proc, None
    if p and p.poll() is None:
        p.kill()


def use_token(token_id: str, token_secret: str) -> None:
    stop_login()
    set_state(step="look")
    rc, _ = run(["-m", "modal", "token", "set", "--token-id", token_id, "--token-secret", token_secret])
    if rc:
        return set_state(step="error", text="Modal did not accept this token", log="", back="login")
    look()


def tail(text: str, lines: int = 12) -> str:
    return "\n".join([x.rstrip() for x in text.splitlines() if x.strip()][-lines:])


def save_theme() -> None:
    """Saves the last theme you picked. Two at once wait for each other."""
    with theme_lock:
        rc, _ = run(["-c", SAVE_THEME, DICT, theme["id"]])
        theme["error"] = "The theme is not saved. Pick it in Cubby." if rc else ""


def deploy(passphrase: str, region: str) -> None:
    started = time.time()
    set_state(step="busy", text="Saving your passphrase" if passphrase else "Uploading", started=started)
    if passphrase:
        values = auth_values(passphrase)
        rc, out = run(["-m", "modal", "secret", "create", "--force", SECRET, *values])
        if rc:
            for v in values:
                out = out.replace(v.split("=", 1)[1], "***")
            return set_state(step="error", text="Could not save the passphrase", log=tail(out), back="look")
    set_state(step="busy", text="Uploading", started=started)
    p = popen(["-m", "modal", "deploy", str(ROOT / "dash_app.py")], {**os.environ, "MODAL_REGION": region})
    lines = []
    for line in p.stdout:
        lines.append(plain(line).rstrip())
        if re.search(r"Building image|=> Step|Running build", line):
            set_state(step="busy", text="Building", started=started)
        elif re.search(r"Created (web )?function|Created .* => ", line):
            set_state(step="busy", text="Almost done", started=started)
    out = "\n".join(lines)
    # Modal names every web address. The one of "cubby-send" is only for moving to another account.
    url = re.search(r"https://(?![a-zA-Z0-9._-]*cubby-send)[a-zA-Z0-9._-]+\.modal\.run", out)
    if p.wait() or not url:
        (ROOT / "logs").mkdir(exist_ok=True)
        (ROOT / "logs" / "deploy.log").write_text(out, encoding="utf-8")
        return set_state(step="error", text="The deploy did not work", log=tail(out), back="look")
    set_state(step="busy", text="Starting Cubby", started=started)
    stop_old(started)
    if not wait_until_new(url[0]):
        return set_state(step="error", text="The new Cubby does not answer. Try again in a few minutes", log="", back="look")
    with theme_lock:  # a theme that was picked just now is saved first
        pass
    run(["-c", SAVE_VERSION, DICT, NEWEST])
    print(f"  Dashboard: {url[0]}\n")
    set_state(step="done", url=url[0])


def wait_until_new(url: str) -> bool:
    """The old one can still give some answers while it closes. So we want a few new ones in a row.
    False when nothing answers at all: one that can't start lets you wait."""
    mark = f'name="cubby-version" content="{NEWEST}"'
    end = time.time() + LONGEST_WAIT
    new_ones = 0
    is_there = False
    while new_ones < 3 and time.time() < end:
        try:
            with urllib.request.urlopen(f"{url}/login", timeout=20) as answer:
                new_ones = new_ones + 1 if mark in answer.read(20_000).decode("utf-8", "replace") else 0
                is_there = True
        except OSError:
            new_ones = 0
        time.sleep(1)
    return is_there


def stop_old(before: float) -> None:
    """Modal starts the new Cubby only when the old one is gone, and the old one stays on for as long as you use it.
    So we stop its container. Servers have their own containers: a game that is on goes on."""
    rc, out = run(["-c", OLD_CONTAINER, DICT, str(before)])
    old = re.search(r"\bta-\w+", out)
    if not rc and old:
        run(["-m", "modal", "container", "stop", "--graceful", "--yes", old[0]])


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def _send(self, code: int, body: bytes, kind: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if KEY:
            self.send_header("Access-Control-Allow-Origin", SITE)
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Cubby, X-Cubby-Key")
            self.send_header("Access-Control-Max-Age", "3600")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: dict, code: int = 200) -> None:
        self._send(code, json.dumps(data).encode(), "application/json")

    def _ours(self) -> bool:
        """Only this page may talk to us, not another website that is open in the same browser."""
        if KEY:
            return hmac.compare_digest(self.headers.get("X-Cubby-Key", "").encode(), KEY.encode())
        host = self.headers.get("Host", "")
        ok = re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d+)?", host) or (CLOUD and re.fullmatch(r"\d+-" + re.escape(CLOUD), host))
        return bool(ok)

    def do_OPTIONS(self) -> None:
        """The browser asks first if the setup website may talk to this machine."""
        self._send(204 if KEY else 403, b"", "text/plain")

    def do_GET(self) -> None:
        if not self._ours():
            return self._json({"ok": False}, 403)
        if self.path == "/api/state":
            with lock:
                return self._json({**state, "now": time.time(), "theme": theme["id"], "theme_error": theme["error"]})
        name = "setup.html" if self.path.split("?")[0] == "/" else self.path.split("?")[0].removeprefix("/static/")
        if name not in FILES:
            return self._json({"ok": False}, 404)
        content = (ROOT / "web" / name).read_bytes()
        if name == "setup.html":
            content = content.replace(b"{{VERSION}}", NEWEST.encode())
        self._send(200, content, FILES[name])

    def do_POST(self) -> None:
        # A page of another site cannot send this header without our permission.
        if not self._ours() or self.headers.get("X-Cubby") != "1":
            return self._json({"ok": False}, 403)
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 10000)) or b"{}")
        except ValueError:
            body = {}
        with lock:
            step, installed = state["step"], state.get("installed")
        if self.path == "/api/theme":
            if step not in ("busy", "done") or body.get("theme") not in THEMES:
                return self._json({"ok": False}, 409)
            theme.update(id=body["theme"], error="")
            threading.Thread(target=save_theme, daemon=True).start()
            return self._json({"ok": True})
        job = None
        if self.path == "/api/login" and step in ("login", "form", "error"):
            job = (login,)
        elif self.path == "/api/look" and step in ("form", "error", "done"):
            job = (look,)
        elif self.path == "/api/token" and step in ("login", "error"):
            tid, secret = str(body.get("id") or "").strip(), str(body.get("secret") or "").strip()
            if not re.fullmatch(r"ak-[\w-]{4,80}", tid) or not re.fullmatch(r"as-[\w-]{4,80}", secret):
                return self._json({"ok": False, "error": "That is not a Modal token"}, 400)
            job = (use_token, tid, secret)
        elif self.path == "/api/deploy" and step == "form":
            pw, region = str(body.get("passphrase") or ""), str(body.get("region") or "")
            if region not in REGIONS:
                return self._json({"ok": False, "error": "Pick a region"}, 400)
            if (pw or not installed) and (problem := problem_of(pw)):
                return self._json({"ok": False, "error": problem}, 400)
            job = (deploy, pw, region)
        if not job:
            return self._json({"ok": False, "error": "Wait a moment"}, 409)
        set_state(step="look")  # so a second press does nothing
        threading.Thread(target=job[0], args=job[1:], daemon=True).start()
        self._json({"ok": True})


def update_inside() -> int:
    """`python setup.py --inside-modal`: Cubby updates itself, see servers/self_update.py. It reads what this prints: every
    step as one line of JSON. Older versions of Cubby use this too, so it has to keep working like this."""
    save = set_state

    def tell(**new) -> None:
        save(**new)
        print(json.dumps(new), flush=True)

    globals()["set_state"] = tell
    deploy("", os.environ.get("MODAL_REGION") or "eu")
    return 0 if state["step"] == "done" else 1


def main() -> None:
    print("\n  Cubby setup\n")
    if CLOUD and not importlib.util.find_spec("modal"):
        print("  Installing Modal...\n")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "modal"],
                       check=True, env={**os.environ, "PIP_BREAK_SYSTEM_PACKAGES": "1"})
    elif not importlib.util.find_spec("modal"):
        raise SystemExit("  This Python has no Modal yet. Install it with: pip install modal\n  Guide: https://modal.com/docs/guide/getting-started\n")
    ThreadingHTTPServer.allow_reuse_address = os.name != "nt"  # Windows would share the port with another program
    try:
        server = ThreadingHTTPServer(("0.0.0.0" if KEY else "127.0.0.1", PORT), Page)
    except OSError:  # in use: any free port
        server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=look, daemon=True).start()
    if KEY:
        print("  Ready for the setup website\n")
    elif CLOUD:
        print(f"  Open this link:\n\n  https://{server.server_port}-{CLOUD}\n")
    else:
        url = f"http://localhost:{server.server_port}"
        print(f"  {url}\n  Ctrl+C to stop\n")
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_login()


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside-modal"]:
        sys.exit(update_inside())
    main()
