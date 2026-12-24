# Join to start

A tiny listener for one Minecraft server. It sleeps on [Railway](https://railway.com). When a friend joins its address, it starts the server through the dashboard, lets the player wait on "Logging in...", and then sends the game on to the real address. Playing does not go through Railway.

## Setup

In Cubby: open the server → **Settings** → **Friends can start it**, turn on **Join to start** and press **Connect Railway**. That is all. The rest of this part is the same by hand.

1. Turn on **Join to start** and open **With a terminal** under it. The commands there have your own `GATE_URL` in them.
2. In this folder, with a Railway account:

   ```
   npx -y @railway/cli login
   npx -y @railway/cli init --name cubby
   npx -y @railway/cli add --service minecraft --variables "GATE_URL=<paste>"
   npx -y @railway/cli up --service minecraft
   npx -y @railway/cli tcp-proxy create --port 25565 --service minecraft
   ```

3. On the Railway website: the service → **Settings** → **Deploy** → **Serverless** → turn on, then deploy again. (The Free plan always sleeps.)
4. Paste the address of step 2 (`name.proxy.rlwy.net:12345`) in Cubby, in the field under **With a terminal**. Restart the Minecraft server once if it was on.

## Good to know

- Sending players on needs Minecraft 1.20.5 or newer. Other versions, and versions newer than the list `SEND_ON` in `main.py`, get a message with the real address.
- Player names are not checked with Mojang here. That only matters for who can start the server; the server itself checks accounts as usual.
- `GATE_URL` is a secret. Turn join to start off and on in the dashboard to get a new one.
