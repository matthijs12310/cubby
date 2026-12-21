# Modal Cloud Gaming

Cloud gaming on your own [Modal](https://modal.com) account: run Steam and Windows games (DX11/DXVK) on an on-demand cloud GPU and stream directly to your desktop browser or handheld (e.g. AYN Thor) with WebCodecs H.264, 48 kHz stereo audio, keyboard/mouse Game mode, and 125 Hz controller support with rumble.

### What is Modal?

[Modal](https://modal.com) is a serverless cloud platform for running code on CPUs and GPUs. You pay per second, only while a container runs — when you stop playing, the GPU shuts down and costs nothing.

The free **Starter plan** includes **$30 of compute credit every month**. That is enough for many hours of A10 play to try it out. See [Modal pricing](https://modal.com/pricing).

The same dashboard also runs **Minecraft servers** and a **Windows VPS** on Modal CPUs. Those work on every Modal workspace.

> **Status: cloud gaming is on hold for most new Modal workspaces.** Modal's default GPU runtime (gVisor) only allows CUDA compute, not graphics or video (Vulkan, NVENC), so games can't render. Some older workspaces still have it. Setup checks your workspace once; if it is not allowed, it skips the GPU build and the dashboard shows "on hold" instead of a black screen.

## Quick Start

Paste one line into a terminal. It checks what you have, offers to install what is missing ([git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) — which brings its own Python and Modal), signs you in to Modal, and deploys.

**Linux / macOS / WSL / Cloud Shell**

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/matthijs12310/modal-cloud-gaming/main/install.sh)
```

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/matthijs12310/modal-cloud-gaming/main/install.ps1 | iex
```

Already cloned? Run `bash install.sh` or `powershell -ExecutionPolicy Bypass -File install.ps1` in the folder.

Setup takes about 15 seconds. The GPU image then builds in Modal's cloud (~5 min) — you can close your terminal and watch progress in the dashboard. After that, a GPU boots in ~15–20 s.

Open the printed `https://<you>--cubby.<region>.modal.run` URL. In Chrome you can install it as an app (PWA) for fullscreen landscape play.

### Options

All prompts can be passed as flags (`uv run setup.py --help`):

| Flag | Default | Notes |
|---|---|---|
| `--gpu` | `A10` | `A10` (recommended), `T4` (cheapest), `L4`, `L40S`, `RTX-PRO-6000` |
| `--region` | `eu` | Broad regions (`eu`, `us`, `ap`, `any`) avoid higher pricing |
| `--volume` | `cloud-gaming-data` | Modal Volume for Steam + games (new ones are Volumes v2) |
| `--ssh-key` | auto-detect | Path to a public key, or `none` |
| `--no-build` | | Deploy the dashboard only |
| `--cloud-gaming` | `auto` | `auto`: build the GPU app only if your Modal workspace allows GPU graphics (checked once, ~30 s). `on`: always. `off`: never |

## How It Works

Everything runs in **your own Modal account** as two apps:

- **Dashboard** (`dash_app.py`) — small password-protected web app that scales to zero when idle. Starts/stops the GPU, shows live boot progress, and proxies settings and Steam actions.
- **GPU host** (`gpu_app.py`) — GE-Proton + patched headless DXVK + NVENC H.264 streamer over WebSocket. Built in the cloud by the dashboard's `build_gpu` function.
- **Persistence** — a private Modal Volume (`/persist`) keeps your Steam install, games and login. Nothing is baked into the image or committed to Git.
- **Servers** — Minecraft servers run in Modal Functions (or Sandboxes, your choice) and the Windows VPS in a Modal Sandbox, started by the dashboard (code in `servers/`). Minecraft files live on a second Volume (`cloud-gaming-servers`); the Windows disk is saved as a Modal filesystem snapshot.

Only one GPU container runs at a time.

## Minecraft servers

Sidebar → **Minecraft**. Each server is a [Paper](https://papermc.io) server (Java, plugins) in its own Modal container.

- **Many servers**, each with its own world, version, RAM (2–12 GB), CPU, and `server.properties` settings (MOTD, difficulty, game mode, PvP, whitelist, seed, …).
- **Join address**, best first:
  1. **[playit.gg](https://playit.gg):** a fixed address with the best ping. Needs a free account: press **Connect playit.gg** in the server settings and approve it.
  2. **[Minekube Connect](https://connect.minekube.com):** a fixed address without an account. It has a public server list, so keep the whitelist on for a private server. Players who are not on it get no message and end up in the Minekube lobby. The in-game player list shows an ad for Minekube.
  3. **Modal tunnel:** nothing to set up, but a new `host:port` on every start and a higher ping.
- **Live console** with a command box (`op`, `whitelist add`, `say`, …) and the player list.
- **Stops by itself** after N minutes with no players (default 10), and at the max run time. The world is saved first.
- **Backups:** one click (also while the server runs), download as `.zip`, restore when stopped. **Import** a Java world from a `.zip`.
- **Plugins:** find, install and update them from Modrinth, or upload `.jar` files. They load at the next start.
- **Friends link:** a link where friends can start the server and see the join address, without your password. Off by default.
- **Join to start:** a sleeping listener on Railway starts the server when a friend joins (setup: [railway/README.md](railway/README.md)). You choose who can start it.
- **Players:** see who is online, and manage the whitelist, operators and bans.
- **Two types:** *Cheap* (default, a Modal Function) or *Never interrupted* (a Modal Sandbox, 3x the price). Modal can (rarely) move a cheap server to another machine: players get a warning, the world is saved, and the server starts again by itself in 1-2 minutes. The dashboard shows that it was not a crash.
- **Cost:** a 3 GB server in the EU is about $0.06/h when quiet and up to $0.15/h when very busy (*Never interrupted*: $0.19–0.44/h). You pay for the reserved CPU (default half a core) plus the extra CPU the server really uses. Nothing while stopped (only Volume storage). Files live on the `cloud-gaming-servers` Volume.
- "Latest" picks the newest Paper version with a stable build, and never moves a world to an older version.

By starting a server you accept the [Minecraft EULA](https://aka.ms/MinecraftEULA). Bedrock is not supported (Modal tunnels are TCP only).

## Windows VPS

Sidebar → **Windows VPS**. Windows Server 2025 in a [Modal Windows Sandbox](https://modal.com/docs/guide/sandbox-windows) (beta, CPU only, no GPU).

- **Desktop in the dashboard** (noVNC, works on phones too) and **Remote Desktop (RDP)** from your PC: address, user, password and a `.rdp` file are on the page.
- **Sizes:** 2 CPU / 4 GiB (~$0.52/h), 4 / 8 (~$1.04/h), 8 / 16 (~$2.09/h). Picked at each start.
- **Saved disk:** on stop, the whole disk is saved (installed apps, files, settings). The next start boots it in about 10 s in your region. "Reset to clean Windows" deletes it.
- **Keep open apps** (optional): also saves memory, so Windows wakes up with your apps still open in ~5 s. Modal can't pin the region for this, so it runs in US East, and the saved memory lasts 7 days (then it boots the saved disk).
- **Stops by itself** when nobody watched the desktop (browser view or RDP) for N minutes (default 15), and at the max run time.

## Features

- **Desktop layout:** top bar controls, large 16:9 stream stage, stats bar, slide-over settings drawer.
- **Handheld layout:** left thumb rail with Quick Access panels and full controller navigation (`D-pad`, `A`, `B`, `LB`/`RB`). In fullscreen the rail hides; bring it back with **`Select + Start`** (hold 0.35 s), the left-edge pill, or a swipe from the left edge.
- **Steam accounts:** switch accounts or sign out without deleting downloaded games.
- **Security:** `scrypt` passphrase + signed `HttpOnly` cookie, per-IP login rate limit, fresh 256-bit stream token on every boot, key-only SSH.

### About the builder secret

`setup.py` stores your Modal token in a separate secret (`cloud-gaming-builder`) so the cloud can build the GPU image. Only `build_gpu` can read it — never the GPU host or the dashboard. You can delete it after the first build:

```bash
uv run modal secret delete cloud-gaming-builder
```

(Re-run `uv run setup.py` to rebuild later.)

## Backup / Transfer

```bash
uv run modal volume get <volume-name> /steam-home ./backup
uv run modal volume put <volume-name> ./backup /steam-home
```

## License

To be added before public release.
