"""Copy your servers, with their worlds, plugins and backups, to another Volume or another Modal account.

    python copy_storage.py --to-profile NAME      another Modal account (add it with `modal token new --profile NAME`)
    python copy_storage.py --to-volume NAME       another Volume in the same account

The copy goes from Modal to Modal, not through your computer. Stop your servers first. Nothing in the old place changes, and
nothing in the new place is overwritten. Did it stop half way? Run it again: it goes on with the files that are missing.
Desktops and devboxes are not copied: Modal does not let their disks go to another account.
"""

import argparse
import os
import sys

import modal
from modal.config import config, config_profiles

DATA = "/data"
FILES_AT_ONCE = 200
# What belongs to one server in the Dict. The rest is about a server that is on, or is made again by itself.
KEPT_KEYS = ("mc_plugins", "mc_pic:icon", "mc_pic:game", "mc_pic:bg")
# These point at the old dashboard.
OLD_LINKS = ("gate_token", "gate_address", "gate_service", "wake_token")

app = modal.App("cubby-copy", image=modal.Image.from_registry("python:3.13-slim-trixie").pip_install("modal"))


def copy_files(volume_name: str) -> str:
    """Runs on Modal, next to the old Volume. Copies the files that are not there yet, or have another size."""
    client = modal.Client.from_credentials(os.environ["TO_ID"], os.environ["TO_SECRET"])
    target = modal.Volume.from_name(volume_name, client=client)
    try:
        there = {entry.path.strip("/"): entry.size for entry in target.iterdir("/servers", recursive=True)}
    except (modal.exception.NotFoundError, FileNotFoundError):
        there = {}
    todo = []
    for folder, _, names in os.walk(f"{DATA}/servers"):
        for name in names:
            path = os.path.join(folder, name)
            if os.path.islink(path) or name == "session.lock":
                continue
            size, goes_to = os.path.getsize(path), os.path.relpath(path, DATA)
            if there.get(goes_to) != size:
                todo.append((path, goes_to, size))
    total, done = sum(size for *_, size in todo) or 1, 0
    for start in range(0, len(todo), FILES_AT_ONCE):
        part = todo[start:start + FILES_AT_ONCE]
        with target.batch_upload(force=True) as upload:
            for path, goes_to, _ in part:
                upload.put_file(path, "/" + goes_to)
        done += sum(size for *_, size in part)
        print(f"{100 * done // total}%", flush=True)
    return f"{len(todo)} files, {done / 1e6:.0f} MB"


def account(profile: str | None) -> tuple[str, str]:
    use_env = profile is None
    key = config.get("token_id", profile=profile, use_env=use_env), config.get("token_secret", profile=profile, use_env=use_env)
    if not all(key):
        sys.exit(f"Not logged in. Run: modal token new --profile {profile}" if profile else "Not logged in. Run: modal token new")
    return key


def settings_to_copy(old, new) -> dict:
    """What to write in the new Dict. Stops when something is not right."""
    servers = old.get("mc_servers") or {}
    if not servers:
        sys.exit("There are no servers to copy.")
    running = [config["name"] for server_id, config in servers.items() if old.get(f"mc_run:{server_id}")]
    if running:
        sys.exit(f"Stop these servers first: {', '.join(running)}")
    new_servers = new.get("mc_servers") or {}
    both = [servers[server_id]["name"] for server_id in servers if server_id in new_servers]
    if both:
        sys.exit(f"The new place already has: {', '.join(both)}. Delete them there first.")
    settings = {}
    for server_id, config_of_server in servers.items():
        new_servers[server_id] = {key: value for key, value in config_of_server.items() if key not in OLD_LINKS}
        for name in KEPT_KEYS:
            if (value := old.get(f"{name}:{server_id}")) is not None:
                settings[f"{name}:{server_id}"] = value
    if connections := old.get("mc_playit"):  # playit.gg, also with the addresses that no server uses
        settings["mc_playit"] = {**(new.get("mc_playit") or {}), **connections}
    return {**settings, "mc_servers": new_servers}


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--from-profile", help="the Modal account to copy from (default: the one you use now)")
    options.add_argument("--from-volume", default="cubby-servers")
    options.add_argument("--from-dict", default="cloud-gaming-state")
    options.add_argument("--to-profile", help="the Modal account to copy to (default: the same)")
    options.add_argument("--to-volume", default="cubby-servers")
    options.add_argument("--to-dict", help="where the settings go (default: the same name, or <volume>-state in the same account)")
    options.add_argument("--region", default="eu", help="where the copying runs (default: eu)")
    wants = options.parse_args()
    for profile in (wants.from_profile, wants.to_profile):
        if profile and profile not in config_profiles():
            sys.exit(f"There is no Modal profile {profile}. Make it with: modal token new --profile {profile}")

    from_key = account(wants.from_profile)
    to_key = account(wants.to_profile) if wants.to_profile else from_key
    is_same_account = to_key == from_key
    if is_same_account and wants.to_volume == wants.from_volume:
        sys.exit("Say where it goes: --to-profile NAME or --to-volume NAME")
    to_dict = wants.to_dict or (f"{wants.to_volume}-state" if is_same_account else wants.from_dict)

    old_client, new_client = modal.Client.from_credentials(*from_key), modal.Client.from_credentials(*to_key)
    old = modal.Dict.from_name(wants.from_dict, client=old_client)
    new = modal.Dict.from_name(to_dict, client=new_client, create_if_missing=True)
    settings = settings_to_copy(old, new)
    modal.Volume.from_name(wants.to_volume, client=new_client, create_if_missing=True, version=2).hydrate()

    copy = app.function(
        volumes={DATA: modal.Volume.from_name(wants.from_volume, client=old_client).read_only()},
        secrets=[modal.Secret.from_dict({"TO_ID": to_key[0], "TO_SECRET": to_key[1]})],
        region=wants.region, cpu=2, memory=2048, timeout=6 * 3600, serialized=False,
    )(copy_files)
    with modal.enable_output(), app.run(client=old_client):
        print("Copying", ", ".join(server["name"] for server in settings["mc_servers"].values()), flush=True)
        print("Copied", copy.remote(wants.to_volume))
    for key, value in settings.items():  # the list of servers is the last one, so it only shows what is complete
        new.put(key, value)
    print("Done.")
    if is_same_account:
        print(f"To use it, deploy with MODAL_SERVERS_VOLUME={wants.to_volume} and MODAL_DICT_NAME={to_dict}.")
    print("Servers with a playit.gg or Minekube address keep it. Do not run the old and the new one at the same time.")


if __name__ == "__main__":
    main()
