"""Cubby: a password-protected dashboard for Minecraft and Terraria servers, and desktops (Windows and Linux) on your own Modal account.

This file only makes the parts on Modal: the functions, their machines, and the storage.
`cubby` is the web app (small, CPU, stops when idle). Its code is in dashboard/, and its pages are in web/.
It starts the other functions. Their code is in servers/.
"""

import functools
import os
import time
import traceback
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent
# How Modal builds the machines. Without this it depends on the age of your account, and an older Modal program
# refuses the newest one. So: the newest one that this program knows.
NEW_BUILDER = Path(modal.__file__).parent / "builder" / "2026.10.txt"
os.environ.setdefault("MODAL_IMAGE_BUILDER_VERSION", "2026.10" if NEW_BUILDER.exists() else "2025.06")
VERSION = "0.39.3"  # shown under the name in the dashboard; keep pyproject.toml the same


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

# How the machines are made. Modal keeps every step, and only makes it again when something in it changes. But between
# two steps it saves and loads everything, and some of its build machines are slow. So there is little work, in few steps,
# and the downloads run at the same time. Modal's own `debian_slim` is not used: it installs compilers for half a minute.
base_image = modal.Image.from_registry("python:3.13-slim-trixie")
NOT_COPIED = ["**/__pycache__", "**/node_modules"]
OUR_SETTINGS = [f"ENV {name}={value}" for name, value in DEPLOY_ENV.items()]


def _unpack(url: str, folder: str) -> str:
    """A command that downloads a .tar.gz into this folder. With Python, so there is nothing to install first."""
    download = ("import shutil, sys, urllib.request as web;"
                " shutil.copyfileobj(web.urlopen(web.Request(sys.argv[1], headers={'User-Agent': 'cubby'})), sys.stdout.buffer)")
    return f'mkdir -p {folder} && python -c "{download}" {url} | tar xz -C {folder} --strip-components=1'


def _at_the_same_time(*commands: str) -> str:
    """One step that runs all of these at once. It fails when one of them fails."""
    started = " ".join(f"( {command} ) & jobs=\"$jobs $!\";" for command in commands)
    return f"RUN jobs=''; {started} for job in $jobs; do wait $job || exit 1; done"


# web/dashboard.js is the page, already made from frontend/ (see frontend/README.md).
dash_image = base_image.dockerfile_commands(
    "COPY servers/mob_textures.py /opt/",
    _at_the_same_time(
        "pip install -q --no-cache-dir --no-compile --disable-pip-version-check fastapi 'uvicorn[standard]' httpx webauthn",
        # The viewer of the desktops (behind the login of the dashboard).
        _unpack(f"https://github.com/novnc/noVNC/archive/refs/tags/{NOVNC_VERSION}.tar.gz", "/opt/novnc"),
        # Pictures of animals for an easter egg, from Mojang's own Minecraft client. Not in this repo.
        "python /opt/mob_textures.py /opt/web",
    ),
    context_dir=ROOT,
    ignore=NOT_COPIED,
).dockerfile_commands(
    *OUR_SETTINGS,
    "COPY web /opt/web",
    "COPY dashboard /root/dashboard",
    "COPY servers /root/servers",
    "COPY railway /root/railway",
    context_dir=ROOT,
    ignore=NOT_COPIED,
)

# Minecraft servers: Java 8 to 25 (the supervisor picks one per Minecraft version).
# No local files here, so the dashboard can start sandboxes from the image built at deploy time.
JAVA = "https://api.adoptium.net/v3/binary/latest/{}/ga/linux/x64/jre/hotspot/normal/eclipse"
mc_image = base_image.dockerfile_commands(
    _at_the_same_time(
        # Microsoft's Bedrock server needs this one.
        "apt-get -qq update && apt-get -qq install -y --no-install-recommends libcurl4t64 > /dev/null && rm -rf /var/lib/apt/lists/*",
        *[
        f"{_unpack(JAVA.format(version), f'/opt/java/{version}')} && /opt/java/{version}/bin/java -version"
        for version in (8, 11, 17, 21, 25)
    ]),
)


def _with_our_code(image: modal.Image) -> modal.Image:
    return image.dockerfile_commands(*OUR_SETTINGS, "COPY servers /root/servers", "COPY railway /root/railway", context_dir=ROOT, ignore=NOT_COPIED)


mc_fn_image = _with_our_code(mc_image)
small_image = _with_our_code(base_image)


def with_own_errors(function):
    """The dashboard asks Modal for the result of these functions. An error of ours must not look like an error of Modal
    itself, or like "it is still busy" (TimeoutError). See dashboard/calls.py."""
    @functools.wraps(function)
    def work(*args):
        try:
            return function(*args)
        except Exception as error:
            traceback.print_exc()
            raise RuntimeError(str(error) or repr(error)) from None

    return work


@app.function(image=small_image, cpu=0.125, memory=256, timeout=24 * 3600)
@with_own_errors
def desktop_session(desktop_id: str, settings: dict) -> dict:
    """Runs one desktop: boots the sandbox, watches idle time, saves the disk on stop."""
    from servers import desktops

    return desktops.run_session(state_dict, modal.current_function_call_id(), desktop_id, settings, SERVERS_REGION)


@app.function(
    image=mc_fn_image, cpu=(0.5, 2), memory=4096, timeout=8 * 3600, region=SERVERS_REGION,
    volumes={"/data": servers_volume}, single_use_containers=True,
)
@with_own_errors
def mc_server(sid: str, run_id: str) -> str:
    """One running Minecraft server (cheap type). The dashboard sets CPU, RAM and timeout per start."""
    from servers import mc_host

    return mc_host.run_server(state_dict, servers_volume, sid, run_id)


@app.function(image=small_image, cpu=0.125, memory=128, timeout=900, region=SERVERS_REGION)
def mc_waiting_room(sid: str, code: str, url: str) -> None:
    """Players wait here for a minute or two while their server gets a new machine."""
    from servers import waiting_room

    waiting_room.run(state_dict, sid, code, url)


@app.function(image=mc_fn_image, cpu=(1, 8), memory=5120, timeout=900, region=SERVERS_REGION, volumes={"/data": servers_volume})
def mc_fast(kind: str, version: str) -> int:
    """Once per Minecraft version: the files for a fast start. Takes about a minute."""
    from servers import mc_host

    servers_volume.reload()
    code = mc_host.make_fast(kind, version)
    servers_volume.commit()
    return code


@app.function(image=small_image, cpu=0.125, memory=128, timeout=300, schedule=modal.Period(days=1))
def keep_settings() -> int:
    """Modal deletes a Dict entry that nobody reads for 7 days: your list of servers. So this reads them once a day."""
    keys = list(state_dict.keys())
    for k in keys:
        state_dict.get(k)
    return len(keys)


@app.function(image=mc_fn_image, cpu=1, memory=1024, timeout=1800, volumes={"/data": servers_volume})
@with_own_errors
def mc_tool(sid: str, name: str, action: str) -> dict:
    """Backup, restore or import of the world of a server that is off, or a short playit.gg run."""
    from servers import world_tool

    return world_tool.run(state_dict, servers_volume, sid, name, action)


@app.function(
    name=f"cubby-send-{ROUTING_REGION}", image=dash_image, cpu=(0.5, 4), memory=1024, scaledown_window=60, max_containers=1,
    region=SERVERS_REGION, routing_region=ROUTING_REGION, volumes={"/data": servers_volume},
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="cubby-send" if APP_NAME == "modal-cloud-gaming" else f"{APP_NAME}-cubby-send")
def cubby_send():
    """Gives everything to your Cubby on another account. Only with the code that you make on the page Move."""
    from servers import move

    return move.make_sender(state_dict, Path("/data"), servers_volume.reload)


@app.function(image=small_image, cpu=(0.5, 4), memory=1024, timeout=12 * 3600, region=SERVERS_REGION, volumes={"/data": servers_volume})
@with_own_errors
def cubby_receive() -> None:
    """Gets everything from your Cubby on another account."""
    from servers import move

    move.receive(state_dict, servers_volume, Path("/data"))


@app.function(image=small_image, cpu=(0.5, 4), memory=1024, timeout=900, max_containers=1)
@with_own_errors
def cubby_update() -> None:
    """Installs the newest Cubby over this one."""
    from servers import self_update

    self_update.run(state_dict)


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
        waiting_room=mc_waiting_room,
        world_tool=mc_tool,
        prepare_fast_start=mc_fast,
        run_desktop=desktop_session,
        send_files=cubby_send,
        receive_files=cubby_receive,
        update_cubby=cubby_update,
        dashboard=cubby,
    )
    # For the setup: it stops this container after an update, or the old Cubby stays on.
    state_dict.put("dashboard", {"id": os.environ.get("MODAL_TASK_ID", ""), "started": time.time()})
    return create_app(parts, VERSION, web_folder=Path("/opt/web"), novnc_folder=Path("/opt/novnc"))
