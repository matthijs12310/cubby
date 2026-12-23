"""Cubby installs a newer Cubby over itself. Runs in a function of its own on Modal (cubby_update in dash_app.py).

A function on Modal may do things in your account, so this needs no login and no key. It gets the newest code from GitHub,
and lets the setup.py in there do the rest: the same as when you run it yourself.

What the page shows is in the Dict, under "update": {step: "busy", "done" or "error", text, part, problem, started}
"""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from pathlib import Path

CODE = "https://github.com/matthijs12310/cubby/archive/refs/heads/main.tar.gz"
MOST_BYTES = 100 << 20
FOLDER = Path("/tmp/new-cubby")
PYTHON = Path("/tmp/modal/bin/python")
PARTS = {"Uploading": 0.35, "Building": 0.5, "Almost done": 0.75, "Starting Cubby": 0.85}  # how far it is then


def run(state, code: str = CODE) -> None:
    started = time.time()

    def tell(step: str, **more) -> None:
        state.put("update", {"step": step, "started": started, **more})

    try:
        tell("busy", text="Downloading", part=0.1)
        _get_ready(code)
        problem = _install(lambda text: tell("busy", text=text, part=PARTS.get(text, 0.5)))
    except Exception as error:
        problem = f"{type(error).__name__}: {error}"[:300]
    if problem:
        print("[update] did not work:", problem, flush=True)
        return tell("error", problem=problem)
    tell("done")


def _get_ready(code: str) -> None:
    """The new code, and the program of Modal. What is in this machine has only the half of it."""
    problems = []

    def get_modal() -> None:
        try:
            subprocess.run([sys.executable, "-m", "venv", str(PYTHON.parent.parent)], env=_clean_env(), check=True, timeout=60)
            subprocess.run([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check", "modal"],
                           env=_clean_env(), check=True, timeout=180)
        except (OSError, subprocess.SubprocessError) as error:
            problems.append(error)

    other = threading.Thread(target=get_modal)
    other.start()
    try:
        _download(code)
    finally:
        other.join()
    if problems:
        raise RuntimeError("Modal's program could not be installed") from problems[0]


def _download(code: str) -> None:
    shutil.rmtree(FOLDER, ignore_errors=True)
    packed = FOLDER.with_suffix(".tar.gz")
    with urllib.request.urlopen(urllib.request.Request(code, headers={"User-Agent": "cubby"}), timeout=30) as answer:
        data = answer.read(MOST_BYTES + 1)
    if len(data) > MOST_BYTES:
        raise RuntimeError("The download is too big")
    packed.write_bytes(data)
    with tarfile.open(packed) as files:
        files.extractall(FOLDER, filter="data")


def _clean_env() -> dict:
    """Without the Python parts that Modal puts in its machines. With the settings of this Cubby, for setup.py."""
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"}
    return {**env, **{name.removeprefix("MCG_"): value for name, value in env.items() if name.startswith("MCG_")}}


def _install(tell) -> str:
    """Gives what went wrong, or ""."""
    setup = next(FOLDER.glob("*/setup.py"))
    if "--inside-modal" not in setup.read_text(encoding="utf-8"):  # it would open its page, and wait forever
        return "This version can't install itself. Use the setup page."
    work = subprocess.Popen([str(PYTHON), "-u", str(setup), "--inside-modal"], env=_clean_env(), cwd=setup.parent,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    last, said = {}, ""
    for line in work.stdout:
        try:
            now = json.loads(line)
        except ValueError:
            now = None
        if not isinstance(now, dict) or "step" not in now:
            print(line, end="", flush=True)
            continue
        if now["step"] == "busy" and now.get("text") != said:
            said = now.get("text") or ""
            tell(said)
        last = now
    if work.wait() == 0 and last.get("step") == "done":
        return ""
    if last.get("log"):
        print(last["log"], flush=True)
    return last.get("text") or "It stopped too early"
