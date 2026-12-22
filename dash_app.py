"""Cubby: a password-protected dashboard for Minecraft servers and a Windows VPS on your own Modal account.

This file only makes the parts on Modal: the functions, their machines, and the storage.
`cubby` is the web app (small, CPU, stops when idle). Its code is in dashboard/, and its pages are in web/.
It starts the other functions. Their code is in servers/.
"""

import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent
VERSION = "0.14.0"  # shown under the name in the dashboard; keep pyproject.toml the same


def _setting(name: str, default: str) -> str:
    """Deploy-time setting. Inside containers the value baked into the image (MCG_<name>) wins,
    because Modal sets some MODAL_* variables itself (MODAL_REGION is the container's own region)."""
    return os.environ.get(f"MCG_{name}") or os.environ.get(name) or default


APP_NAME = _setting("MODAL_APP_NAME", "modal-cloud-gaming")
SECRET_NAME = _setting("MODAL_SECRET_NAME", "cloud-gaming-auth")
DICT_NAME = _setting("MODAL_DICT_NAME", "cloud-gaming-state")
REGION = _setting("MODAL_REGION", "eu")
# Minecraft worlds, plugins and backups (one folder per server).
SERVERS_VOLUME_NAME = _setting("MODAL_SERVERS_VOLUME", "cubby-servers")
NOVNC_VERSION = "v1.7.0"
NODE_VERSION = "v24.24.0"  # makes the page, see frontend/
# Settings chosen at deploy time, baked into the images so the containers use the same values.
DEPLOY_ENV = {
    f"MCG_{k}": v
    for k, v in {
        "MODAL_APP_NAME": APP_NAME,
        "MODAL_SECRET_NAME": SECRET_NAME,
        "MODAL_DICT_NAME": DICT_NAME,
        "MODAL_REGION": REGION,
        "MODAL_SERVERS_VOLUME": SERVERS_VOLUME_NAME,
    }.items()
}

app = modal.App(APP_NAME)
state_dict = modal.Dict.from_name(DICT_NAME, create_if_missing=True)
auth_secret = modal.Secret.from_name(SECRET_NAME)


def _volume_exists(name: str) -> bool:
    try:
        modal.Volume.from_name(name).hydrate()
        return True
    except modal.exception.NotFoundError:
        return False


if modal.is_local():
    # Before December 2026 the volume had another name. Renaming it keeps the files.
    if SERVERS_VOLUME_NAME == "cubby-servers" and not _volume_exists("cubby-servers") and _volume_exists("cloud-gaming-servers"):
        modal.Volume.rename("cloud-gaming-servers", "cubby-servers")
    modal.Volume.objects.create(SERVERS_VOLUME_NAME, version=2, allow_existing=True)
servers_volume = modal.Volume.from_name(SERVERS_VOLUME_NAME, create_if_missing=True)
# Region for Minecraft / Windows sandboxes (None = anywhere).
SERVERS_REGION = None if REGION.strip().lower() in ("", "any", "auto") else REGION
# Web traffic goes through the Modal region closest to the servers. Modal only accepts this on the first
# deploy of a function, so the region is part of the function name.
ROUTING_REGION = next((v for k, v in {"eu": "eu-west", "uk": "eu-west", "us-west": "us-west", "ap": "ap-south"}.items()
                       if (SERVERS_REGION or "").lower().startswith(k)), "us-east")
WEB_NAME = f"cubby-{ROUTING_REGION}"

dash_image = (
    modal.Image.debian_slim()
    .apt_install("curl", "ca-certificates")
    # noVNC browser client for the Windows VPS viewer (served behind the dashboard login).
    .run_commands(
        f"curl -fsSL https://github.com/novnc/noVNC/archive/refs/tags/{NOVNC_VERSION}.tar.gz | tar xz -C /opt"
        " && mv /opt/noVNC-* /opt/novnc"
    )
    .pip_install("fastapi", "uvicorn[standard]", "httpx")
    .env(DEPLOY_ENV)
    # Pictures of animals for an easter egg, from Mojang's own Minecraft client. Not in this repo.
    .add_local_file(str(ROOT / "servers" / "mob_textures.py"), "/opt/mob_textures.py", copy=True)
    .run_commands("python /opt/mob_textures.py /opt/web")
    # The page: frontend/ is made into one file, dashboard.js. This is in the image, so nobody needs Node on their computer.
    .run_commands(f"curl -fsSL https://nodejs.org/dist/{NODE_VERSION}/node-{NODE_VERSION}-linux-x64.tar.gz"
                  " | tar xz -C /usr/local --strip-components=1")
    .add_local_file(str(ROOT / "frontend" / "package.json"), "/opt/frontend/package.json", copy=True)
    .add_local_file(str(ROOT / "frontend" / "package-lock.json"), "/opt/frontend/package-lock.json", copy=True)
    .run_commands("cd /opt/frontend && npm ci --no-audit --no-fund")
    .add_local_file(str(ROOT / "frontend" / "vite.config.js"), "/opt/frontend/vite.config.js", copy=True)
    .add_local_dir(str(ROOT / "frontend" / "src"), "/opt/frontend/src", copy=True)
    .run_commands("cd /opt/frontend && npm run build")
    .add_local_dir(str(ROOT / "web"), "/opt/web", copy=True)
    .run_commands("cp /opt/frontend/dist/dashboard.js /opt/web/")
    .add_local_python_source("dashboard", "servers", copy=True)
)

# Minecraft server sandboxes: Java 17/21/25 (the supervisor picks one per Minecraft version).
# No local files here, so the dashboard can start sandboxes from the image built at deploy time.
mc_image = (
    modal.Image.debian_slim()
    .apt_install("curl", "ca-certificates", "unzip")
    .run_commands(
        "for v in 8 11 17 21 25; do mkdir -p /opt/java/$v && curl -fsSL"
        " https://api.adoptium.net/v3/binary/latest/$v/ga/linux/x64/jre/hotspot/normal/eclipse"
        " | tar xz -C /opt/java/$v --strip-components=1; done && /opt/java/21/bin/java -version"
    )
)

mc_fn_image = mc_image.env(DEPLOY_ENV).add_local_python_source("servers", copy=True)

win_image = modal.Image.debian_slim().env(DEPLOY_ENV).add_local_python_source("servers", copy=True)


@app.function(image=win_image, cpu=0.125, memory=256, timeout=24 * 3600)
def win_session(size: str = "s", idle_min: int = 15, max_hours: int = 8, keep_disk: bool = True,
                fast_resume: bool = False) -> dict:
    """Runs one Windows VPS session: boots the sandbox, watches idle time, saves the disk on stop."""
    from servers import windows

    return windows.run_session(state_dict, modal.current_function_call_id(), size, float(idle_min),
                               float(max_hours), keep_disk, SERVERS_REGION, fast_resume)


@app.function(
    image=mc_fn_image, cpu=(0.5, 2), memory=4096, timeout=8 * 3600, region=SERVERS_REGION,
    volumes={"/data": servers_volume}, single_use_containers=True,
)
def mc_server(sid: str, run_id: str) -> str:
    """One running Minecraft server (cheap type). The dashboard sets CPU, RAM and timeout per start."""
    from servers import mc_host

    return mc_host.run_server(state_dict, servers_volume, sid, run_id)


@app.function(image=mc_fn_image, cpu=(1, 8), memory=5120, timeout=900, region=SERVERS_REGION, volumes={"/data": servers_volume})
def mc_fast(kind: str, version: str) -> int:
    """Once per Minecraft version: the files for a fast start. Takes about a minute."""
    from servers import mc_host

    servers_volume.reload()
    code = mc_host.make_fast(kind, version)
    servers_volume.commit()
    return code


@app.function(image=win_image, cpu=0.125, memory=128, timeout=300, schedule=modal.Period(days=1))
def keep_settings() -> int:
    """Modal deletes a Dict entry that nobody reads for 7 days: your list of servers. So this reads them once a day."""
    keys = list(state_dict.keys())
    for k in keys:
        state_dict.get(k)
    return len(keys)


@app.function(image=mc_fn_image, cpu=1, memory=1024, timeout=1800, volumes={"/data": servers_volume})
def mc_tool(sid: str, name: str, action: str) -> dict:
    """Backup, restore or import of the world of a server that is off, or a short playit.gg run."""
    from servers import world_tool

    return world_tool.run(state_dict, servers_volume, sid, name, action)


@app.function(
    name=WEB_NAME,
    image=dash_image,
    cpu=0.25,
    memory=256,
    scaledown_window=300,  # opening Cubby again within 5 minutes is quick. Costs less than $0.002 each time
    secrets=[auth_secret],
    region=SERVERS_REGION,
    routing_region=ROUTING_REGION,
)
@modal.concurrent(max_inputs=100)  # one container answers all requests of the page at once, or each one starts its own
@modal.asgi_app(label="cubby" if APP_NAME == "modal-cloud-gaming" else f"{APP_NAME}-cubby")
def cubby():
    from dashboard.app import create_app
    from dashboard.cubby import ModalParts

    parts = ModalParts(
        state=state_dict,
        volume=servers_volume,
        region=SERVERS_REGION,
        minecraft_image=mc_image,
        run_minecraft=mc_server,
        world_tool=mc_tool,
        prepare_fast_start=mc_fast,
        run_windows=win_session,
    )
    return create_app(parts, VERSION, web_folder=Path("/opt/web"), novnc_folder=Path("/opt/novnc"))
