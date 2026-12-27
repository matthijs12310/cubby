<img src="web/icon-192.png" alt="" width="72">

# Cubby

Minecraft and Terraria servers, desktops (Windows and Linux) and devboxes on your own [Modal](https://modal.com) account, in one dashboard. Start a server when you want to play; it stops by itself when it is empty.

## Press the button to get your own Cubby

[<img src="docs/deploy.svg" alt="Deploy Cubby" height="60">](https://getcubby.vercel.app)

It takes a few minutes, and you don't have to install anything.

![The home page of Cubby](docs/home.png)

### What is Modal?

[Modal](https://modal.com) is a serverless cloud platform. You pay per second, only while something runs. The free **Starter plan** includes **$30 of compute credit every month**. See [Modal pricing](https://modal.com/pricing). For the $30 you need a payment method on your Modal account. Without one we got $1, which is enough to try it, but Modal can ask for one before you start.

## Quick Start

1. Press [**Deploy Cubby**](https://getcubby.vercel.app), then **Start**.
2. Press **Copy and log in with Modal**, and paste the code there.
3. Go back to the setup page, choose a passphrase and press **Deploy**. This takes about half a minute.
4. Open your dashboard. `getcubby.vercel.app/<your Modal workspace>` is a short link to it.

To update, press **Update** in the menu of Cubby (on a phone it is on **Home**). It shows when there is a newer version, and installs it by itself, without another login.

The setup runs on a small machine that is only for you, and is deleted afterwards. It uses your Modal login only for the setup, and that login ends after an hour. The code is in `setup-site/`.

All places taken? Use [Google Cloud Shell](https://shell.cloud.google.com/cloudshell/editor?cloudshell_git_repo=https://github.com/matthijs12310/cubby&cloudshell_git_branch=main&cloudshell_tutorial=docs/deploy.md&ephemeral=true&show=terminal) or your own computer.

### Or from your own computer

You need Python 3.11 or newer. [Install Modal](https://modal.com/docs/guide/getting-started), then:

```bash
git clone https://github.com/matthijs12310/cubby.git
cd cubby
python setup.py
```

To update, press **Update** in Cubby, or run `git pull` and `python setup.py` again.

While it deploys you can pick a color theme. You can change it later in Cubby.

## How It Works

Everything runs in **your own Modal account**:

- **Dashboard** (`dashboard/`, `frontend/`, `web/`): a small web app that stops when nobody uses it. The home page shows what is on and how much it costs.
- **Minecraft and Terraria servers** run in Modal Functions (or Sandboxes, your choice). Their files live on the `cubby-servers` Volume.
- **Desktops** run in a Modal Sandbox. The disk is saved as a Modal filesystem snapshot.

To take your servers with you to another Modal account, use the page **Move**. For another Volume: `python copy_storage.py --help`.

The code of the servers is in `servers/`. Some names still say "cloud-gaming": this project started as a cloud gaming setup, which was removed (it is still in the Git history).

Pick a color theme with **Theme** in the menu. It is for all your devices, the login page and the friends pages.

Press the icon of a server to pick another one, or use your own picture. Your own picture is also in Minecraft's server list after the next start.

The friends page of each server can have its own colors, background picture and text (server settings, **Look of the page**).

## Minecraft servers

![The page of a Minecraft server](docs/server.png)

Short guides for every part: press **?** in Cubby, or read [web/guides.md](web/guides.md).

Press **New** and pick **Minecraft**. It asks for the kind of server, the Minecraft version, who can join (also friends with an older or newer Minecraft), the size, the world (new or a `.zip`), the join address, who can start it and a name. Each server runs in its own Modal container. The kinds: Paper, Purpur and Folia (plugins), Fabric and NeoForge (mods), Vanilla, [Pumpkin](https://pumpkinmc.org) (experimental: starts in a second, but it is not complete and has no Paper plugins), and Bedrock (Microsoft's own server, for phones, consoles and Windows).

- **Many servers**, each with its own world, version, RAM (2–32 GB), CPU, and `server.properties` settings (MOTD, difficulty, game mode, PvP, whitelist, seed, …).
- **Join address**, best first:
  1. **[playit.gg](https://playit.gg):** a fixed address with the best ping. Needs a free account: make one and approve Cubby once, for all servers. Under **Connections** → **playit.gg** you see your addresses and choose which server has which one. A free account has 4 addresses in 2 groups, and one server per group can be on at a time. You can change the address later in the server settings. The switch **Bedrock players too** (Paper, Purpur, Folia from 1.20.5) gives a second address for Bedrock: Cubby loads [Geyser](https://geysermc.org) and Floodgate, so they need no Java account.
  2. **[Minekube Connect](https://connect.minekube.com):** a fixed address without an account, for Paper, Purpur, Folia, Fabric and Pumpkin. It has a public server list, so keep the whitelist on for a private server. Players who are not on it get no message and end up in the Minekube lobby. On Fabric and Pumpkin the in-game player list shows an ad for Minekube.
  3. **Modal tunnel:** nothing to set up, but a new `host:port` on every start and a higher ping.
- **Other Minecraft versions:** friends with a newer or older Minecraft can join too (Paper, Purpur, Folia, and Fabric on some versions). Turn it on in Settings → General. Cubby adds [ViaVersion](https://viaversion.com) and keeps it up to date.
- **Backups by itself:** every day when somebody played, or as often as you want (tab **Backups**). Cubby keeps the newest 5, and one for each of the last 7 days. Your own backups always stay.
- **Mods and plugins** from Modrinth. Cubby also adds the other mods that a mod needs, like Fabric API.
- **Live console** with a command box (`op`, `whitelist add`, `say`, …) and the player list. The **Logs** tab keeps the logs of the last 30 times the server was on.
- **Stops by itself** after N minutes with no players (default 10), and after its longest run (default 8 hours).
- **Restarts by itself** after the longest run when people play. They get warnings in the chat from 30 minutes before, and a countdown. On Paper, Purpur and Folia the time left is always in the player list (Tab). Players on Java 1.20.5 or newer wait on "Logging in..." and come back by themselves. **+1 h** on the page gives more time, up to 23.5 hours in total. The world is saved first.
- **Backups:** one click (also while the server runs), download as `.zip`, restore when stopped. **Import** a Java world from a `.zip`.
- **Plugins and mods:** find, install and update them from Modrinth, or upload `.jar` files. They load at the next start.
- **Start again:** Settings has **Delete world** (the next start makes a new one) and **Reset server** (all as new, with the same settings and address). Backups stay.
- **Another kind:** Settings → Kind keeps the world. The next start makes a backup first.
- **Friends link:** a link where friends can start the server and see the join address, without your passphrase. It also shows who is playing and when the server stops. The link has the name of the server in it, so someone could guess it. **New link** adds letters that nobody can guess. You choose this when you make the server.
- **Join to start:** a sleeping listener on Railway starts the server when a friend joins (log in with Railway once, and Cubby sets it up). You choose who can start it. It works for Java servers from Minecraft 1.20.5; players with an older version see the real address in place of joining. Railway begins with a trial of 30 days, and its Free plan after that has room for 3 addresses.
- **Players:** see who is online, and manage the whitelist, operators and bans. Someone the whitelist refused shows up under **Wants to join**: press **Allow**. This also works for Bedrock players.
- **Sizes** (measured with test players, at a steady 20 ticks per second with room left): with Paper, Purpur or Folia up to 10 players on Small, 15 on Normal, 30 on Large and Huge. With Fabric or Vanilla 5, 6 and 8, with NeoForge 2, 3 and 6, and with Pumpkin 4, 5 and 6. One Minecraft world uses mostly one CPU thread, so Huge has more memory for mods and big worlds, but does not take more players than Large. You choose its memory and CPU.
- **Move to another Modal account:** the page **Move** in the old Cubby gives a code, and the new Cubby gets everything with it: worlds, plugins, backups, settings and addresses. No Modal token needed. Desktops and devboxes can't go along.
- **Fast start:** the first start of a Minecraft version makes files for it in the background (about a minute, once). After that, Paper, Purpur, Folia and Vanilla start in about half the time.
- **Two types:** *Cheap* (default, a Modal Function) or *Never interrupted* (a Modal Sandbox, 3x the price). Modal can (rarely) move a cheap server to another machine: players get a warning, the world is saved, and the server starts again by itself in 1-2 minutes. The dashboard shows that it was not a crash.
- **Cost:** a 3 GB server in the EU is about $0.06/h when quiet and up to $0.15/h when very busy (*Never interrupted*: $0.19–0.44/h). You pay for the reserved CPU (default half a core) plus the extra CPU the server really uses. Nothing while stopped (only Volume storage).
- "Latest" picks the newest version with a stable build, and never moves a world to an older version.

By starting a server you accept the [Minecraft EULA](https://aka.ms/MinecraftEULA). Bedrock players can join a Java server through playit.gg or Minekube. A server only for Bedrock joins through playit.gg: Bedrock needs UDP, and Modal tunnels are TCP only.

## Terraria servers

Press **New** and pick **Terraria**. It is the same as a Minecraft server: it stops when it is empty, and has a console, players, backups, files, a friends link and playit.gg or a Modal address.

- **Terraria:** the normal server, always the newest version, because friends with the newest game can't join an older one.
- **TShock:** for plugins and permissions. Put the `.dll` files of plugins in the `plugins` folder (**Files**). It is often some weeks behind the game, and until then friends with a newer game can't join.
- **Settings:** password, number of players and a message. The size, difficulty and seed are for a new world.
- **Your own world:** stop the server, and put the `.wld` file at `world/world.wld` in **Files**.
- **Cost:** a small server is about $0.03/h when quiet.

### Mods (tModLoader)

Pick **tModLoader** as the kind, and search for mods in the **Mods** tab. They come from the Steam Workshop, and you need no Steam account for that. The mods that a mod needs come with it.

- At each start the server gets the newest version of each mod, because Steam gives your friends the newest too.
- Friends need [tModLoader](https://store.steampowered.com/app/1281930/tModLoader/) (free, for who has Terraria). It gets the mods from the server when they join. The friends page shows a list with links, because big mods come faster from Steam.
- Mods need memory: Calamity alone takes 1.5 GB. Take **Normal** for big mods.
- Your own `.tmod` file works too: upload it in the same tab.

## Files

Sidebar → **Files**: everything on your Volume. Open folders, download, upload (also by dropping files on the list) and delete. The files of a running server can't be changed: stop it first. Each server also has a **Files** tab with only its own files.

## Desktops

**New** → **Windows** or **Linux**. You can have more than one, and they can run at the same time.

- **Windows:** Windows Server 2025 in a [Modal Windows Sandbox](https://modal.com/docs/guide/sandbox-windows) (beta).
- **Linux:** Ubuntu or Debian with XFCE, KDE Plasma or MATE, and Fedora with XFCE, MATE or Cinnamon. It runs in a virtual machine of its own, with Firefox in it and `sudo` without a password. The first start of each kind takes a few minutes, because Modal installs it then. After that it takes seconds.
- All of them: CPU only, no GPU, and no sound.
- **In the dashboard** (noVNC, works on phones too) and with **Remote Desktop (RDP)** from your PC: address, user, password and a `.rdp` file are on the page.
- **Price:** Windows from $0.23/h, Linux from $0.10/h in Europe. You pay the low price while it does nothing, and more only while it uses the CPU. You can pick another size before each start.
- **No free computer in Europe?** After 20 seconds you can press **Start anywhere**. Cubby keeps looking in Europe too and takes the first one.
- **Saved disk:** on stop, the whole disk is saved (installed apps, files, settings). The next start boots it in about 10 s in your region. **Start clean** deletes it.
- **Keep apps open** (Windows only, optional): also saves memory, so Windows wakes up with your apps still open in ~5 s. Modal can't pin the region for this, so it runs in US East, and the saved memory lasts 7 days (then it boots the saved disk).
- **Stops by itself** when nobody watched the desktop (browser view or RDP) for N minutes (default 15), and at the max run time.

## Devboxes

**New** → **Devbox**: an empty Linux machine to program on. It starts in a few seconds.

- **Always on it:** Python with uv, Node, Git, the GitHub CLI and Docker with Compose. You are user `cubby`, with `sudo`.
- **If you want:** VS Code in the browser, Claude Code, Codex and OpenCode. You can switch them on later too.
- **Get in** through the terminal on its page, with SSH (the command and password are on the page), or with VS Code on your own computer. Your public SSH key goes in once, for all devboxes.
- **Keep everything**, or **throw it away** at each stop. A kept devbox is saved at each stop, and every 30 minutes while it is on.
- **Stops by itself** when nobody is connected and no program works. A task that runs or an AI agent that works keeps it on, until the max run time.
- **Price:** from $0.10/h, like a Linux desktop. It is a virtual machine, because Docker needs that. Modal asks the same price for it.
- The terminal and VS Code run on a Modal address with a long secret in it. Don't share that address: who has it can use the devbox.

## Security

`scrypt` passphrase, signed `HttpOnly` cookie, a limit on wrong tries (also for all strangers together), and a fresh token for every server start. Your Modal token is not stored in the cloud.

**Passkeys** are optional: **Security** in the menu → **Add a passkey**. Then you log in with your face, finger or PIN, and the passphrase is off. Lost all your passkeys? Press **Can't log in?** on the login page, log in to Modal, and choose a new passphrase. Your servers stay. A passkey belongs to one address, so make a new one after a move. With a passkey on one address, the passphrase is off on all addresses of your Cubby. **Log out everywhere else** is there too.

The setup can make a passphrase of four random words, from the [list of the EFF](https://www.eff.org/dice) (CC BY 3.0).

Plugins and mods are programs from strangers. Each server runs as its own user, so they can only open the files of that server, and no keys.

## Backup

Backups of a world are in the dashboard. To copy all server files to your PC:

```bash
modal volume get cubby-servers /servers ./backup
```

## License

[MIT](LICENSE): you may use, change and share the code, also in your own projects. The word list `web/words.txt` is from the EFF (CC BY 3.0).

Cubby is not made by or connected to Mojang, Microsoft, Re-Logic or Modal.
