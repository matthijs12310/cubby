"""Small client for the playit.gg API: connect an account, make a tunnel, read its address.

Two running servers must not use the same playit agent (the same secret key), see dashboard/playit_setup.py. The calls are the ones playit's own open source agent uses.
"""

import secrets

from . import software

API = "https://api.playit.gg"
AGENT_URL = "https://github.com/playit-cloud/playit-agent/releases/latest/download/playit-linux-amd64"
AGENT_FILE = "playit-2"  # on the Volume. The first versions, saved as "playit", do not know the Bedrock tunnel
HELLO_S = 90  # how long say_hello runs at most
AGENT_VERSION = "playit 2.1.1"
LOCAL_PORT = 25565
BEDROCK = "nethernet-with-signaling"  # the free tunnel type for Bedrock
BEDROCK_PORT = 19132
CLOSED_PORT = 1  # for the addresses of servers that are off: nobody listens there

# Errors of /v1/tunnels/create that the user can solve. All others show playit's own code.
CREATE_ERRORS = {
    "RequiresVerifiedAccount": "Verify your email address on playit.gg first, then press Try again.",
    "RequiresPlayitPremium": "Your playit.gg account has no place for another address. Delete one on the playit page.",
    "AgentVersionTooOld": "playit.gg could not see this server. Press Try again.",
}


class PlayitError(Exception):
    def __init__(self, code: str, bad_key: bool = False):
        super().__init__(code)
        self.code, self.bad_key = code, bad_key


async def _call(path: str, body: dict, key: str = "", kind: str = "Agent-Key"):
    import httpx

    headers = {"Authorization": f"{kind} {key}"} if key else {}
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.post(API + path, json=body, headers=headers)
    try:
        j = r.json()
    except Exception:
        raise PlayitError(f"HTTP {r.status_code}") from None
    data = j.get("data")
    if j.get("status") == "success":
        return data
    if j.get("status") == "error" and isinstance(data, dict):
        raise PlayitError(str(data.get("message") or data.get("type")), bad_key=data.get("type") == "auth")
    raise PlayitError(data if isinstance(data, str) else str(data)[:120])


def new_code() -> str:
    return secrets.token_hex(5)


def claim_url(code: str) -> str:
    return f"https://playit.gg/claim/{code}"


async def claim_step(code: str) -> str:
    """WaitingForUserVisit, WaitingForUser, UserAccepted or UserRejected."""
    return await _call("/claim/setup", {"code": code, "agent_type": "self-managed", "version": AGENT_VERSION})


async def claim_key(code: str) -> str:
    return (await _call("/claim/exchange", {"code": code}))["secret_key"]


def tunnel_type(kind: str) -> str:
    if kind == "bedrock":
        return BEDROCK
    return "terraria" if kind in software.TERRARIA_KINDS else "minecraft-java"


def port_of(type_: str) -> int:
    return BEDROCK_PORT if type_ == BEDROCK else LOCAL_PORT


async def read_agent(key: str) -> dict:
    """{"id", "premium", "tunnels"} of the agent with this key. A tunnel has "id", "type", "address" ("" while playit
    makes it), "port" on our machine, and "problem"."""
    d = await _call("/v1/agents/rundata", {}, key)
    tunnels = []
    for t in d.get("tunnels") or []:
        fields = {f.get("name"): f.get("value") for f in (t.get("agent_config") or {}).get("fields") or []}
        port = str(fields.get("local_port") or "")
        off = t.get("disabled_reason")
        tunnels.append({
            "id": t["id"], "type": t.get("tunnel_type") or "", "address": str(t.get("display_address") or "")[:120],
            "port": int(port) if port.isdigit() else None, "problem": f"playit turned this address off: {off}" if off else "",
        })
    for t in d.get("pending") or []:
        tunnels.append({"id": t["id"], "type": t.get("tunnel_type") or "", "address": "", "port": None, "problem": ""})
    return {"id": d["agent_id"], "premium": bool((d.get("permissions") or {}).get("has_premium")), "tunnels": tunnels}


async def set_port(key: str, agent_id: str, tunnel_id: str, port: int) -> None:
    """Where the players of this address go on the machine of the server. playit does it in about 2 seconds."""
    await _call("/tunnels/update", {"tunnel_id": tunnel_id, "local_ip": "127.0.0.1", "local_port": port,
                                    "agent_id": agent_id, "enabled": True}, key)


async def create_tunnel(key: str, name: str, type_: str) -> str:
    protocol, port = "both" if type_ == BEDROCK else "tcp", port_of(type_)
    name = "".join(ch for ch in name if ch.isascii() and (ch.isalnum() or ch in " -_")).strip()[:30] or "cubby"
    agent_id = (await _call("/v1/agents/rundata", {}, key))["agent_id"]
    try:
        # The older form: playit's live API refuses the v1 form with "failed to parse body".
        d = await _call("/tunnels/create", {
            "name": name, "tunnel_type": type_, "port_type": protocol, "port_count": 1,
            "origin": {"type": "agent", "data": {"agent_id": agent_id, "local_ip": "127.0.0.1", "local_port": port}},
            "enabled": True, "alloc": None, "firewall_id": None, "proxy_protocol": None,
        }, key)
    except PlayitError as e:
        if "parse" not in e.code.lower():
            raise
        config = {"fields": [{"name": "local_ip", "value": "127.0.0.1"}, {"name": "local_port", "value": str(port)}]}
        d = await _call("/v1/tunnels/create", {
            "ports": {"type": "tunnel-type", "details": type_},
            "origin": {"type": "agent", "data": {"agent_id": agent_id, "config": config}},
            "enabled": True, "alloc": None, "name": name, "firewall_id": None,
        }, key)
    return d["id"]


def say_hello(key: str, wanted) -> dict:
    """playit makes a tunnel only after its agent ran once with this key. Runs the agent (without a Minecraft
    server) until wanted() is False, at most HELLO_S seconds. Runs in a small Modal Function."""
    import subprocess
    import tempfile
    import time
    import urllib.request
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        exe = Path("/data/bin", AGENT_FILE)  # the servers keep a copy here
        if not exe.exists():
            exe = Path(tmp) / "playit"
            req = urllib.request.Request(AGENT_URL, headers={"User-Agent": "modal-cloud-gaming"})
            with urllib.request.urlopen(req, timeout=60) as r:
                exe.write_bytes(r.read())
            exe.chmod(0o755)
        p = subprocess.Popen([str(exe), f"--secret={key}", "--platform-docker", f"--cert-dir={tmp}/certs",
                              f"--socket-path={tmp}/playitd.sock"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + HELLO_S
        try:
            while time.time() < end and p.poll() is None and wanted():
                time.sleep(2)
            code = p.poll()
        finally:
            p.kill()
            p.wait()
    print(f"[playit] agent ran once{'' if code is None else f', but stopped by itself with code {code}'}", flush=True)
    return {"ok": code is None}


async def delete_tunnel(key: str, tunnel_id: str) -> None:
    await _call("/tunnels/delete", {"tunnel_id": tunnel_id}, key)


# ---- with an API key, which you make on playit.gg. The key of an agent may not do these.

async def list_agents(api_key: str) -> list[dict]:
    """[{"id", "name", "online"}], all agents of the account."""
    agents = (await _call("/agents/list", {}, api_key, "Api-Key"))["agents"]
    return [{"id": agent["id"], "name": agent.get("name") or "Agent without a name",
             "online": (agent.get("status") or {}).get("state") == "connected"} for agent in agents]


async def delete_agent(api_key: str, agent_id: str) -> None:
    strategy = {"type": "delete_tunnels", "details": None}
    await _call("/agents/delete", {"agent_id": agent_id, "tunnels_strategy": strategy}, api_key, "Api-Key")
