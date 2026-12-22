"""Linux desktops: which there are, how Modal makes them, and what runs in them.

There is no Modal image with a desktop, so the first start of a distro makes one (a few minutes, once). After that
Modal keeps it. The screen is TigerVNC; Remote Desktop (xrdp) shows the same screen.
"""

import modal

DISTROS = {
    "ubuntu": {"name": "Ubuntu", "from": "ubuntu:26.04"},
    "debian": {"name": "Debian", "from": "debian:13"},
    "fedora": {"name": "Fedora", "from": "fedora:44"},
}
# `start` is the program that opens the whole desktop.
LOOKS = {
    "xfce": {
        "name": "XFCE",
        "start": "startxfce4",
        "apt": "xfce4 xfce4-terminal mousepad ristretto thunar-archive-plugin",
        "ubuntu": "xubuntu-wallpapers",
        "dnf": "xfce4-session xfce4-settings xfce4-panel xfwm4 xfdesktop xfce4-appfinder xfce4-terminal Thunar mousepad"
               " ristretto thunar-archive-plugin greybird-xfwm4-theme greybird-dark-theme elementary-xfce-icon-theme",
    },
    "kde": {
        "name": "KDE Plasma",
        "start": "startplasma-x11",
        "apt": "plasma-desktop plasma-workspace kwin-x11 konsole dolphin kate ark gwenview breeze kde-config-gtk-style"
               " systemsettings plasma-discover",
        "ubuntu": "plasma-session-x11",
    },
    "mate": {
        "name": "MATE",
        "start": "mate-session",
        "apt": "mate-desktop-environment-core mate-terminal mate-control-center pluma engrampa eom mate-themes",
        "ubuntu": "mate-indicator-applet mate-applet-brisk-menu mate-applets mate-media",
        "dnf": "mate-session-manager mate-panel marco caja mate-terminal mate-control-center mate-settings-daemon"
               " mate-media mate-desktop mate-backgrounds mate-themes mate-menus pluma engrampa eom",
    },
    # Only for Fedora: its KDE does not work on this kind of screen (X11) any more.
    "cinnamon": {
        "name": "Cinnamon",
        "start": "cinnamon-session",
        "dnf": "cinnamon cinnamon-session cinnamon-settings-daemon cinnamon-control-center nemo nemo-fileroller gnome-terminal xed eom"
               " mint-themes mint-y-icons mesa-dri-drivers",
    },
}
USER = "cubby"


def looks_of(distro: str) -> dict:
    return {name: look for name, look in LOOKS.items() if ("dnf" if distro == "fedora" else "apt") in look}


APT_ALWAYS = ("tigervnc-standalone-server tigervnc-tools xrdp dbus-x11 x11-xserver-utils sudo curl wget nano git unzip htop"
              " ca-certificates procps iproute2 locales fonts-dejavu fonts-noto-color-emoji adwaita-icon-theme")
DNF_ALWAYS = ("tigervnc-server-minimal xrdp dbus-x11 dbus-daemon xrandr xsetroot sudo curl wget2-wget nano git unzip htop"
              " ca-certificates procps-ng iproute hostname passwd which glibc-langpack-en dejavu-sans-fonts"
              " google-noto-color-emoji-fonts adwaita-icon-theme firefox")
# Some download servers of Fedora are very slow: take another one then. "nocaps": the machine that builds the image does
# not allow file capabilities, and without this the whole installation stops there.
DNF_OPTIONS = " ".join(f"--setopt={option}" for option in (
    "install_weak_deps=False", "max_parallel_downloads=20", "minrate=300k", "timeout=10", "tsflags=nocaps"))
# Firefox of Ubuntu is a snap, and that needs more than a container. This is the normal one, from Mozilla itself.
FIREFOX = ("curl -fsSL https://packages.mozilla.org/apt/repo-signing-key.gpg -o /etc/apt/keyrings/mozilla.asc"
           " && echo 'deb [signed-by=/etc/apt/keyrings/mozilla.asc] https://packages.mozilla.org/apt mozilla main'"
           " > /etc/apt/sources.list.d/mozilla.list"
           " && printf 'Package: *\\nPin: origin packages.mozilla.org\\nPin-Priority: 1000\\n' > /etc/apt/preferences.d/mozilla"
           " && apt-get update -q && apt-get install -qy firefox")

# Runs as root when the machine starts, also with a saved disk (it is not on that disk itself). $PASSWORD is for the screen, Remote Desktop and sudo.
START = r"""
set -u
id cubby >/dev/null 2>&1 || useradd -m -s /bin/bash cubby
echo "cubby:$PASSWORD" | chpasswd
echo 'cubby ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/cubby; chmod 440 /etc/sudoers.d/cubby
rm -rf /tmp/.X0-lock /tmp/.X11-unix /tmp/.ICE-unix /run/dbus /run/xrdp /var/run/xrdp /run/user/1000
mkdir -p /run/dbus /run/xrdp /etc/cubby; mkdir -m 1777 /tmp/.X11-unix /tmp/.ICE-unix
install -d -m 700 -o cubby -g cubby /run/user/$(id -u cubby)
[ -s /etc/machine-id ] || dbus-uuidgen > /etc/machine-id
dbus-daemon --system --fork
echo "$PASSWORD" | vncpasswd -f > /etc/cubby/screen; chown cubby /etc/cubby/screen; chmod 600 /etc/cubby/screen
as_cubby() { setsid runuser -u cubby -- env -C /home/cubby HOME=/home/cubby USER=cubby LOGNAME=cubby SHELL=/bin/bash \
  DISPLAY=:0 LANG=C.UTF-8 XDG_RUNTIME_DIR=/run/user/$(id -u cubby) XDG_SESSION_TYPE=x11 LIBGL_ALWAYS_SOFTWARE=1 \
  MOZ_DISABLE_CONTENT_SANDBOX=0 "$@"; }
as_cubby Xvnc :0 -geometry 1440x900 -depth 24 -rfbport 5900 -SecurityTypes VncAuth -PasswordFile /etc/cubby/screen \
  -AlwaysShared -AcceptSetDesktopSize -desktop Cubby >/tmp/screen.log 2>&1 &
for i in $(seq 100); do [ -S /tmp/.X11-unix/X0 ] && break; sleep 0.1; done

# Remote Desktop: the same screen, with the same password.
[ -s /etc/cubby/key.pem ] || openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj /CN=cubby \
  -keyout /etc/cubby/key.pem -out /etc/cubby/cert.pem 2>/dev/null
chgrp xrdp /etc/cubby/key.pem; chmod 640 /etc/cubby/key.pem; chown xrdp:xrdp /run/xrdp
cat > /etc/cubby/xrdp.ini <<X
[Globals]
ini_version=1
fork=true
port=3389
security_layer=tls
runtime_user=xrdp
runtime_group=xrdp
crypt_level=high
certificate=/etc/cubby/cert.pem
key_file=/etc/cubby/key.pem
autorun=Cubby
allow_channels=true
max_bpp=32
[Logging]
LogFile=/tmp/xrdp.log
LogLevel=WARNING
[Channels]
cliprdr=true
[Cubby]
name=Cubby
lib=libvnc.so
username=na
password=ask
ip=127.0.0.1
port=5900
X
xrdp --config /etc/cubby/xrdp.ini >/dev/null 2>&1

# When you log out in the menu, the desktop just opens again.
while true; do as_cubby dbus-launch --exit-with-session "$1" >/tmp/desktop.log 2>&1; sleep 2; done
"""


def image(distro: str, look: str) -> modal.Image:
    start = modal.Image.from_registry(DISTROS[distro]["from"])
    chosen = LOOKS[look]
    if distro == "fedora":
        return start.dockerfile_commands(f"RUN dnf install -y {DNF_OPTIONS} {DNF_ALWAYS} {chosen['dnf']} && dnf clean all")
    browser = FIREFOX if distro == "ubuntu" else "apt-get install -qy firefox-esr"
    return start.dockerfile_commands(
        "ENV DEBIAN_FRONTEND=noninteractive",
        "RUN apt-get update -q && apt-get install -qy --no-install-recommends "
        f"{APT_ALWAYS} {chosen['apt']} {chosen.get(distro, '')} && {browser} && apt-get clean",
    )


def command(look: str) -> tuple[str, ...]:
    return "bash", "-c", START, "cubby", LOOKS[look]["start"]
