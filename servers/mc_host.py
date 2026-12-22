"""Runs one Minecraft server inside a Modal Function (the cheap "flex" type).

Functions cost 1/3 of a Sandbox, but Modal can (rarely) interrupt them to use the machine for
something else. Modal then sends SIGINT and runs the same call again on another machine. We use the
time in between to warn the players, save the world and write it to the Volume.

Dict keys:
  mc_run:<id>  written by the dashboard: run_id, token, call_id, started_at, cfg (settings of this run)
  mc_net:<id>  written here: run_id, tunnel addresses and what happened with interruptions
"""

import json
import os
import signal
import subprocess
import time
from pathlib import Path

SUPERVISOR = Path(__file__).parent / "mc_supervisor.py"
HANDOVER_WAIT_S = 45  # the interrupted copy must be done with the world before a new one opens it


def supervisor_code() -> str:
    """The supervisor with software.py inside: one program, so the server's machine needs none of our other files."""
    software = SUPERVISOR.with_name("software.py").read_text(encoding="utf-8")
    return (f"import sys, types\nsoftware = sys.modules['software'] = types.ModuleType('software')\nexec({software!r}, software.__dict__)\n"
            + SUPERVISOR.read_text(encoding="utf-8"))


def build_env(sid: str, run: dict) -> dict:
    """Environment of the supervisor (used for Functions and Sandboxes)."""
    cfg = run["cfg"]
    env = {
        "MC_ID": sid, "MC_TOKEN": run["token"], "MC_KIND": cfg.get("kind") or "paper", "MC_WAS": cfg.get("was") or "",
        "MC_VERSION": cfg["version"], "MC_RAM_MB": str(cfg["ram_mb"]),
        "MC_IDLE_MIN": str(cfg["idle_min"]),
        # accepts-transfers: the Railway listener may send players on to this server.
        "MC_ICON": run.get("icon") or "",  # own picture for Minecraft's server list
        "MC_ALLOW": ",".join(cfg.get("allow") or []),
        "MC_PROPS": json.dumps({**(cfg.get("props") or {}), "accepts-transfers": bool(cfg.get("gate_token")),
                                "enforce-secure-profile": cfg.get("address") != "minekube"}),
        "MC_DEADLINE": str(run["started_at"] + int(cfg["max_hours"]) * 3600),
        "MC_ADDRESS": cfg.get("address") or "modal",
        "PYTHONUNBUFFERED": "1",
    }
    if cfg.get("address") == "playit":
        env["PLAYIT_SECRET"] = cfg.get("playit_secret") or ""
    if cfg.get("address") == "minekube":
        env["CONNECT_ENDPOINT"] = cfg["minekube_name"]  # read by the plugin itself
    return env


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
            child = subprocess.Popen(["python3", "-c", supervisor_code()],
                                     env=env, start_new_session=True)
            try:
                return f"exit {child.wait()}"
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
