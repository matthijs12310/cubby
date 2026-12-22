"""A devbox: a Linux machine to program on, without a screen. You use it over SSH, or in the browser.

It is a Modal Sandbox like the desktops, and servers/desktops.py watches it. It is always a virtual machine, because
Docker needs that. That costs the same as Modal's other kind (gVisor).
"""

import modal

SSH_PORT = 22
TERMINAL_PORT = 7681
CODE_PORT = 8080
USER = "cubby"

VSCODE = "1.109.5"  # github.com/gitpod-io/openvscode-server
TTYD = "1.7.7"  # github.com/tsl0922/ttyd, the terminal in the browser
NODE = "26"

# What you can switch on. "npm": installed when the devbox starts, so you always get the newest one.
EXTRAS = {
    "vscode": {"name": "VS Code", "about": "In the browser"},
    "claude": {"name": "Claude Code", "npm": "@anthropic-ai/claude-code"},
    "codex": {"name": "Codex", "npm": "@openai/codex"},
    "opencode": {"name": "OpenCode", "npm": "opencode-ai"},
}

# Runs as root when the machine starts, also with a saved disk (it is not on that disk itself).
# $PASSWORD is for SSH, $TOKEN is in the links of the terminal and VS Code, $KEYS are your public SSH keys.
START = r"""
set -u
password=$PASSWORD token=$TOKEN keys=$KEYS vscode=$VSCODE packages=$PACKAGES
unset PASSWORD TOKEN KEYS VSCODE PACKAGES
id cubby >/dev/null 2>&1 || useradd -m -s /bin/bash -G docker cubby
echo "cubby:$password" | chpasswd
echo 'cubby ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/cubby; chmod 440 /etc/sudoers.d/cubby
hostname devbox; grep -q devbox /etc/hosts || echo '127.0.0.1 devbox' >> /etc/hosts
mkdir -p /run/sshd /etc/cubby; rm -f /run/docker.pid /run/docker/containerd/containerd.pid
printf '%s\n' "$keys" > /etc/ssh/cubby_keys; chmod 644 /etc/ssh/cubby_keys
ssh-keygen -A >/dev/null
# Everybody comes from Modal's address here, so a stranger with wrong passwords would lock you out too: no penalties.
/usr/sbin/sshd -o PerSourcePenalties=no -o PermitRootLogin=no -o MaxAuthTries=4 -o ClientAliveInterval=30 -o 'AllowUsers=cubby' \
  -o PasswordAuthentication=yes -o 'AuthorizedKeysFile=.ssh/authorized_keys /etc/ssh/cubby_keys'
dockerd >/tmp/docker.log 2>&1 &
as_cubby() { setsid runuser -u cubby -- env -C /home/cubby HOME=/home/cubby USER=cubby LOGNAME=cubby SHELL=/bin/bash \
  LANG=C.UTF-8 TERM=xterm-256color PATH=/home/cubby/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin "$@"; }
# tmux keeps the terminal, also when you close the page. The link is the password, so it is only readable by you.
as_cubby ttyd -W -p 7681 -b "/$token" -t fontSize=15 -t disableLeaveAlert=true -t 'theme={"background":"#121312"}' \
  tmux new -A -s main >/tmp/terminal.log 2>&1 &
if [ "$vscode" = 1 ]; then
  as_cubby /opt/vscode/bin/openvscode-server --host 0.0.0.0 --port 8080 --connection-token "$token" \
    --telemetry-level off --default-folder /home/cubby >/tmp/vscode.log 2>&1 &
fi
[ -z "$packages" ] || as_cubby npm install -g --no-fund --no-audit $packages >/tmp/extras.log 2>&1 &
exec sleep infinity
"""

_PATH_LINE = 'export PATH=\\"$HOME/.local/bin:$PATH\\"'


def image() -> modal.Image:
    """Made once, the first time. Modal keeps it after that."""
    return modal.Image.from_registry("ubuntu:26.04").dockerfile_commands(
        "ENV DEBIAN_FRONTEND=noninteractive",
        "RUN apt-get update -q && apt-get install -qy --no-install-recommends openssh-server sudo tmux git gh curl wget"
        " ca-certificates nano vim less unzip zip xz-utils jq ripgrep htop procps iproute2 iputils-ping rsync locales file"
        " build-essential python3 python3-pip python3-venv python3-dev docker.io docker-buildx docker-compose-v2 iptables"
        f" && curl -fsSL https://nodejs.org/dist/latest-v{NODE}.x/SHASUMS256.txt -o /tmp/node"
        " && curl -fsSL https://nodejs.org/dist/latest-v" + NODE + ".x/$(grep -o 'node-v.*-linux-x64.tar.xz' /tmp/node)"
        " | tar xJ -C /usr/local --strip-components=1"
        " && curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh"
        f" && curl -fsSL https://github.com/tsl0922/ttyd/releases/download/{TTYD}/ttyd.x86_64 -o /usr/local/bin/ttyd"
        " && chmod +x /usr/local/bin/ttyd && mkdir -p /opt/vscode"
        f" && curl -fsSL https://github.com/gitpod-io/openvscode-server/releases/download/openvscode-server-v{VSCODE}/"
        f"openvscode-server-v{VSCODE}-linux-x64.tar.gz | tar xz -C /opt/vscode --strip-components=1"
        # Things you install with npm go to your own folder, so they need no sudo.
        " && printf 'prefix=${HOME}/.local\\n' >> /etc/skel/.npmrc"
        f" && echo \"{_PATH_LINE}\" | tee /etc/profile.d/cubby.sh >> /etc/skel/.bashrc"
        " && printf 'set -g mouse on\\nset -g history-limit 50000\\nset -g status off\\nset -g default-terminal tmux-256color\\n'"
        " > /etc/tmux.conf"
        " && rm -f /etc/ssh/ssh_host_* /tmp/node && rm -rf /etc/update-motd.d/* && apt-get clean",
    )


def command() -> tuple[str, ...]:
    return "bash", "-c", START


def secret(creds: dict, extras: list[str], keys: str) -> modal.Secret:
    return modal.Secret.from_dict({
        "PASSWORD": creds["admin_pw"], "TOKEN": creds["vnc_pw"], "KEYS": keys,
        "VSCODE": "1" if "vscode" in extras else "",
        "PACKAGES": " ".join(EXTRAS[name]["npm"] for name in extras if "npm" in EXTRAS[name]),
    })


def links(state: dict, creds: dict) -> dict:
    """The terminal and VS Code in the browser. Who has such a link can use the devbox."""
    web, token = state.get("web") or {}, creds.get("vnc_pw")
    if not token or state.get("status") != "running":
        return {}
    found = {"terminal": f"https://{web['terminal']}/{token}/"} if web.get("terminal") else {}
    if web.get("code"):
        found["code"] = f"https://{web['code']}/?tkn={token}"
    return found


# Prints how many connections there are, and how long the processor worked (in 1/100 s).
USE = (f"grep -hE '^ *[0-9]+: [0-9A-F]+:({SSH_PORT:04X}|{TERMINAL_PORT:04X}|{CODE_PORT:04X}) [0-9A-F]+:[0-9A-F]+ 01 '"
       " /proc/net/tcp* | wc -l; awk '/^cpu /{print $2+$3+$4+$7+$8}' /proc/stat")
BUSY_CPU = 0.15  # of one processor: a program that works keeps the devbox on, also when nobody is connected
