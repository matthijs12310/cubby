"""Runs one Minecraft server inside a Modal Function (the cheap "flex" type).

Functions cost 1/3 of a Sandbox, but Modal can (rarely) interrupt them to use the machine for
something else. Modal then sends SIGINT and runs the same call again on another machine. We use the
time in between to warn the players, save the world and write it to the Volume.

Dict keys:
  mc_run:<id>  written by the dashboard: run_id, token, call_id, started_at, cfg (settings of this run),
               deadline (only when you gave it more time)
  mc_net:<id>  written here: run_id, tunnel addresses and what happened with interruptions
"""

import ast
import base64
import functools
import io
import json
import lzma
import os
import signal
import subprocess
import time
import tokenize
from pathlib import Path

from . import software

SUPERVISOR = Path(__file__).parent / "mc_supervisor.py"
HELPERS = ("software", "own_user", "pumpkin", "terraria", "tmodloader", "minekube_gate", "via", "bedrock", "run_log", "quiet", "extras")
MODAL_LIMIT_S = 24 * 3600  # Modal ends every machine after this
LONGEST_RUN_S = MODAL_LIMIT_S - 1800  # so there is always time to save
HANGS_AFTER_S = 900  # a server that is still there so long after its end does not answer any more
HANDOVER_WAIT_S = 45  # the interrupted copy must be done with the world before a new one opens it


def supervisor_code() -> str:
    """The supervisor with its helpers inside: one program, so the server's machine needs none of our other files."""
    helpers = ""
    for name in HELPERS:
        code = without_comments(SUPERVISOR.with_name(f"{name}.py").read_text(encoding="utf-8"))
        helpers += f"{name} = sys.modules[{name!r}] = types.ModuleType({name!r})\nexec({code!r}, {name}.__dict__)\n"
    return "import sys, types\n" + helpers + without_comments(SUPERVISOR.read_text(encoding="utf-8"))


def without_comments(code: str) -> str:
    """The machine does not need our explanations, and they are a big part of the code. Every line keeps its number, so
    an error in the log still points to the right place."""
    lines = code.splitlines()
    for token in tokenize.generate_tokens(io.StringIO(code).readline):
        if token.type == tokenize.COMMENT:
            row, column = token.start
            lines[row - 1] = lines[row - 1][:column].rstrip()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node, clean=False):
            text = node.body[0]
            if lines[text.lineno - 1][:text.col_offset].strip() or text.end_col_offset != len(lines[text.end_lineno - 1].encode()):
                continue  # something else is on the same line
            lines[text.lineno - 1:text.end_lineno] = [" " * text.col_offset + "''"] + [""] * (text.end_lineno - text.lineno)
    return "\n".join(lines) + "\n"


@functools.cache
def supervisor_packed() -> str:
    """The same, as one short argument. A Sandbox takes 64 KB of arguments at most."""
    code = base64.b85encode(lzma.compress(supervisor_code().encode(), preset=9)).decode()  # these letters have no quotes
    return f"import base64, lzma\nexec(compile(lzma.decompress(base64.b85decode('{code}')), 'supervisor', 'exec'))"


def uses_bedrock(cfg: dict) -> bool:
    """Is it a Bedrock server, or a Java server that lets Bedrock players in through playit.gg?"""
    kind = cfg.get("kind") or "paper"
    return kind == "bedrock" or bool(cfg.get("bedrock")) and software.can_use_geyser(kind, cfg["version"])


def bedrock_address(cfg: dict) -> str:
    """The address for Bedrock players with its port, like "some-name.tun.ply.gg:29889", or ""."""
    return (cfg.get("playit_bedrock_address") or "") if cfg.get("address") == "playit" and uses_bedrock(cfg) else ""


def joins(cfg: dict) -> dict:
    """Which other versions of Minecraft can join, see via.py. {}: never chosen."""
    return (cfg.get("joins") or {}) if software.can_use_via(cfg.get("kind") or "paper", cfg["version"]) else {}


def ends_at(run: dict) -> float:
    """The end of the longest run. "deadline" is there when you gave it more time."""
    return run.get("deadline") or run["started_at"] + float(run["cfg"]["max_hours"]) * 3600


def takes_players(cfg: dict) -> bool:
    """May another address send players on to this server? For join to start, and for the restart after the longest run."""
    return bool(cfg.get("gate_token") or cfg.get("restart_at_end"))


def build_env(sid: str, run: dict) -> dict:
    """Environment of the supervisor (used for Functions and Sandboxes)."""
    cfg = run["cfg"]
    bedrock = bedrock_address(cfg)
    env = {
        "MC_ID": sid, "MC_NAME": cfg.get("name") or "World", "MC_TOKEN": run["token"], "MC_KIND": cfg.get("kind") or "paper", "MC_WAS": cfg.get("was") or "",
        "MC_VERSION": cfg["version"], "MC_RAM_MB": str(cfg["ram_mb"]),
        "MC_IDLE_MIN": str(cfg["idle_min"]),
        "MC_BACKUP_HOURS": str(cfg.get("backup_hours", 24)),
        "MC_ICON": run.get("icon") or "",  # for Minecraft's server list
        "MC_ICON_IS_OWN": "1" if str(cfg.get("icon") or "").startswith("own:") else "",
        "MC_ALLOW": ",".join(cfg.get("allow") or []),
        "MC_PROPS": json.dumps({**(cfg.get("props") or {}), "accepts-transfers": takes_players(cfg),
                                # games before 1.19 can't sign their chat
                                "enforce-secure-profile": cfg.get("address") != "minekube" and not bedrock and not joins(cfg).get("older")}),
        "MC_DEADLINE": str(ends_at(run)),
        "MC_LATEST": str(run["started_at"] + LONGEST_RUN_S),
        "MC_HOME": run.get("home") or "",
        "MC_BEDROCK": bedrock,
        "MC_JOINS": json.dumps(joins(cfg)),
        "MC_ADDRESS": cfg.get("address") or "modal",
        "MC_MODS": ",".join(cfg.get("mods") or []),  # tModLoader: numbers on the Steam Workshop
        "PYTHONUNBUFFERED": "1",
    }
    if cfg.get("address") == "playit":
        env["PLAYIT_SECRET"] = cfg.get("playit_secret") or ""
    if cfg.get("address") == "minekube":
        env["CONNECT_ENDPOINT"] = cfg["minekube_name"]  # read by the plugin itself
        env["MC_MINEKUBE_KEY"] = cfg.get("minekube_key") or ""
    return env


def make_fast(kind: str, version: str) -> int:
    """The files that make this version start fast. Runs in a machine of its own, away from your worlds."""
    env = {**os.environ, "MC_MAKE": "1", "MC_ID": "fast", "MC_TOKEN": "-", "MC_KIND": kind, "MC_VERSION": version}
    return subprocess.run(["python3", "-c", supervisor_packed()], env=env, timeout=800).returncode


def run_server(state_dict, volume, sid: str, run_id: str) -> str:
    import modal

    run_key, net_key = f"mc_run:{sid}", f"mc_net:{sid}"

    def current() -> dict | None:
        r = state_dict.get(run_key, None)
        return r if isinstance(r, dict) and r.get("run_id") == run_id else None

    run = current()
    if not run:
        return "cancelled"  # stopped from the dashboard before (or while) Modal started it again

    # An earlier record of the same run means that Modal started this call again.
    prev = state_dict.get(net_key, None)
    prev = prev if isinstance(prev, dict) and prev.get("run_id") == run_id else None
    count = 0
    if prev:
        count = int(prev.get("interruptions") or 0) + (0 if prev.get("interrupting") else 1)
        since = float(prev.get("interrupted_at") or time.time())
        while not prev.get("released") and time.time() - since < HANDOVER_WAIT_S:
            time.sleep(1)
            prev = state_dict.get(net_key, None) or prev
        if not current():
            return "cancelled"
    volume.reload()

    net = {
        "run_id": run_id, "interruptions": count, "interrupting": False, "released": False,
        "interrupted_at": (prev.get("interrupted_at") or time.time()) if prev else None,
        "world_saved": bool(prev.get("world_saved")) if prev else None,
    }
    env = {**os.environ, **build_env(sid, run)}
    if prev:
        env["MC_RESUMED"] = "saved" if net["world_saved"] else "unsaved"

    child = None
    interrupted = False
    try:
        with modal.forward(8080) as api, modal.forward(25565, unencrypted=True) as game:
            net["api_host"], net["api_port"] = api.tls_socket
            net["join_host"], net["join_port"] = game.tcp_socket
            state_dict.put(net_key, net)
            # Own process group: Modal's signal must reach only this process, so we choose what happens.
            child = subprocess.Popen(["python3", "-c", supervisor_packed()],
                                     env=env, start_new_session=True)
            try:
                while True:
                    try:
                        return f"exit {child.wait(timeout=max(5, ends_at(run) + HANGS_AFTER_S - time.time()))}"
                    except subprocess.TimeoutExpired:
                        run = current() or run  # it may have more time now
                        if time.time() > ends_at(run) + HANGS_AFTER_S:
                            return "hangs"  # the supervisor should have stopped long ago
            except KeyboardInterrupt:
                interrupted = True
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                child.send_signal(signal.SIGUSR1)  # warn players, save, stop
                net.update(interrupting=True, interrupted_at=time.time(), interruptions=count + 1, world_saved=False)
                state_dict.put(net_key, net)
                try:
                    net["world_saved"] = child.wait(timeout=27) == 0
                except subprocess.TimeoutExpired:
                    pass
                net["released"] = True
                state_dict.put(net_key, net)
                raise  # Modal only starts the call again when the interrupt is passed on
    finally:
        if child and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if not interrupted and current():
            state_dict.pop(run_key, None)
            state_dict.pop(net_key, None)
