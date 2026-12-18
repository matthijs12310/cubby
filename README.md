# Modal Cloud Gaming

Cloud gaming on your own [Modal](https://modal.com) account: run Steam and Windows games (DX11/DXVK) on an on-demand cloud GPU and stream directly to your desktop browser or handheld (e.g. AYN Thor) with WebCodecs H.264, 48 kHz stereo audio, keyboard/mouse Game mode, and 125 Hz controller support with rumble.

### What is Modal?

[Modal](https://modal.com) is a serverless cloud platform for running code on CPUs and GPUs. You pay per second, only while a container runs — when you stop playing, the GPU shuts down and costs nothing.

The free **Starter plan** includes **$30 of compute credit every month**. That is enough for many hours of A10 play to try it out. See [Modal pricing](https://modal.com/pricing).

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

Open the printed `https://<you>--modal-cloud-gaming-dashboard.modal.run` URL. In Chrome you can install it as an app (PWA) for fullscreen landscape play.

### Options

All prompts can be passed as flags (`uv run setup.py --help`):

| Flag | Default | Notes |
|---|---|---|
| `--gpu` | `A10` | `A10` (recommended), `T4` (cheapest), `L4`, `L40S`, `RTX-PRO-6000` |
| `--region` | `eu` | Broad regions (`eu`, `us`, `ap`, `any`) avoid higher pricing |
| `--volume` | `cloud-gaming-data` | Modal Volume for Steam + games (new ones are Volumes v2) |
| `--ssh-key` | auto-detect | Path to a public key, or `none` |
| `--no-build` | | Deploy the dashboard only |

## How It Works

Everything runs in **your own Modal account** as two apps:

- **Dashboard** (`dash_app.py`) — small password-protected web app that scales to zero when idle. Starts/stops the GPU, shows live boot progress, and proxies settings and Steam actions.
- **GPU host** (`gpu_app.py`) — GE-Proton + patched headless DXVK + NVENC H.264 streamer over WebSocket. Built in the cloud by the dashboard's `build_gpu` function.
- **Persistence** — a private Modal Volume (`/persist`) keeps your Steam install, games and login. Nothing is baked into the image or committed to Git.

Only one GPU container runs at a time.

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
