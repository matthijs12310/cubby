#!/bin/bash
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  xvfb x11-utils x11-apps xdotool xterm openbox tint2 x11-xserver-utils \
  curl xz-utils unzip pulseaudio pulseaudio-utils dbus dbus-x11 \
  gcc g++ libc6-dev libx11-dev libxext-dev pkg-config git meson ninja-build glslang-tools \
  g++-mingw-w64-x86-64 libvulkan1 vulkan-tools ca-certificates dpkg > /tmp/apt.log 2>&1
update-alternatives --set x86_64-w64-mingw32-g++ /usr/bin/x86_64-w64-mingw32-g++-posix >/dev/null
update-alternatives --set x86_64-w64-mingw32-gcc /usr/bin/x86_64-w64-mingw32-gcc-posix >/dev/null

echo "=== ring painter"
gcc -O2 -o /usr/local/bin/ring_painter /opt/host/ring_painter.c -lX11 -lXext
ls -la /usr/local/bin/ring_painter

echo "=== reaper"
git clone --depth 1 https://github.com/Plagman/reaper.git /opt/reaper-src >/dev/null 2>&1
cd /opt/reaper-src
meson setup build >/dev/null
ninja -C build -j4 >/dev/null
cp build/reaper /opt/reaper-src/reaper
chmod 755 /opt/reaper-src/reaper

echo "=== dxvk headless build"
git clone --depth 1 --branch v2.7.1 --recursive https://github.com/doitsujin/dxvk.git /opt/dxvk-src >/dev/null 2>&1
cd /opt/dxvk-src
git apply /opt/host/dxvk_headless.patch
meson setup build.w64 --cross-file build-win64.txt --buildtype release >/dev/null
ninja -C build.w64 -j4 src/d3d11/d3d11.dll src/dxgi/dxgi.dll >/dev/null
mkdir -p /opt/dxvk-build
cp build.w64/src/dxgi/dxgi.dll /opt/dxvk-build/
cp build.w64/src/d3d11/d3d11.dll /opt/dxvk-build/
ls -la /opt/dxvk-build
rm -rf /opt/dxvk-src

echo "=== GE-Proton"
mkdir -p /opt/proton
cd /opt/proton
curl -sL -o ge10.tgz https://github.com/GloriousEggroll/proton-ge-custom/releases/download/GE-Proton10-34/GE-Proton10-34.tar.gz
tar -xzf ge10.tgz -C /opt/proton
rm -f ge10.tgz
P=/opt/proton/GE-Proton10-34
cd $P/files/bin && cp wine wine.orig && cp wine64 wine
cp /opt/dxvk-build/d3d11.dll $P/files/lib/wine/dxvk/x86_64-windows/d3d11.dll
cp /opt/dxvk-build/dxgi.dll $P/files/lib/wine/dxvk/x86_64-windows/dxgi.dll
# run GE-Proton directly, without Steam Linux Runtime pressure-vessel wrapper
sed -i '/require_tool_appid/d' $P/toolmanifest.vdf
python3 - <<'PY'
p = "/opt/proton/GE-Proton10-34/proton"
s = open(p).read()
inject = '''
os.environ.setdefault("DXVK_HEADLESS", "1")
os.environ.setdefault("DXVK_HEADLESS_FILE", "Z:/dev/shm/dxvk_ring.bin")
os.environ.setdefault("PROTON_USE_XALIA", "0")
os.environ.setdefault("WINEDLLOVERRIDES", "d3d11,dxgi=n,b")
'''
anchor = "from random import randrange\n"
if "DXVK_HEADLESS" not in s and anchor in s:
    s = s.replace(anchor, anchor + inject, 1)
    open(p, "w").write(s)
print("proton env patched:", "DXVK_HEADLESS" in open(p).read())
PY

echo "=== steam base client"
mkdir -p /opt/steam-base /tmp/steamdl
cd /tmp/steamdl
curl -sL --max-time 180 -o steam.deb https://steamcdn-a.akamaihd.net/client/installer/steam.deb
dpkg-deb -x steam.deb root
XZ=$(find root -name 'bootstraplinux*tar.xz' | head -1)
mkdir -p boot
tar -xJf "$XZ" -C boot
if [ ! -f boot/steam.sh ]; then
  inner=$(find boot -maxdepth 2 -name steam.sh | head -1)
  d=$(dirname "$inner"); cp -a "$d"/. boot/
fi
curl -sL --max-time 60 -o manifest https://steamcdn-a.akamaihd.net/client/steam_client_ubuntu12
python3 - <<'PY'
import os, re, subprocess
manifest = open("/tmp/steamdl/manifest", errors="replace").read()
pkgs = re.findall(r'"([A-Za-z0-9_]+)"\s*\{\s*(.*?)\}', manifest, re.S)
os.makedirs("/tmp/steamdl/pkgs", exist_ok=True)
for name, body in pkgs:
    m = re.search(r'"file"\s*"([^"]+)"', body)
    if not m:
        continue
    fn = m.group(1)
    out = f"/tmp/steamdl/pkgs/{name}.zip"
    url = "https://steamcdn-a.akamaihd.net/client/" + fn
    r = subprocess.run(["curl", "-sL", "--max-time", "600", "-o", out, "-w", "%{http_code} %{size_download}", url], capture_output=True, text=True)
    print("fetch", name, fn, "->", r.stdout, flush=True)
    subprocess.run(["unzip", "-oq", out, "-d", "/opt/steam-base"], check=False)
print("steam packages done")
PY
cp -a boot/. /opt/steam-base/
python3 - <<'PY'
import os, shutil
def fix(root):
    changed = 0
    for dp, dn, fn in os.walk(root, topdown=False):
        for name in fn + dn:
            if "\\" not in name:
                continue
            old = os.path.join(dp, name)
            new = os.path.join(root, os.path.relpath(old, root).replace("\\", "/"))
            os.makedirs(os.path.dirname(new), exist_ok=True)
            if os.path.isdir(old) and not os.path.islink(old):
                if os.path.exists(new) and os.path.isdir(new):
                    for child in os.listdir(old):
                        src = os.path.join(old, child)
                        dst = os.path.join(new, child)
                        if os.path.exists(dst):
                            if os.path.isdir(dst) and os.path.isdir(src):
                                for c2 in os.listdir(src):
                                    shutil.move(os.path.join(src, c2), os.path.join(dst, c2))
                                os.rmdir(src)
                            else:
                                os.remove(dst); shutil.move(src, dst)
                        else:
                            shutil.move(src, dst)
                    os.rmdir(old)
                else:
                    os.rename(old, new)
            else:
                if os.path.exists(new) or os.path.islink(new):
                    os.remove(new)
                os.rename(old, new)
            changed += 1
    print(root, "fixed", changed)
fix("/opt/steam-base")
root = "/opt/steam-base"
n = 0
for dp, dn, fn in os.walk(root):
    for f in fn:
        p = os.path.join(dp, f)
        if os.path.islink(p):
            continue
        try:
            head = open(p, "rb").read(4)
        except Exception:
            continue
        if head == b"\x7fELF" or head[:2] == b"#!":
            os.chmod(p, 0o755); n += 1
print("chmod +x", n)
PY
cp -f /opt/reaper-src/reaper /opt/steam-base/steamrt64/reaper
chmod 755 /opt/steam-base/steamrt64/reaper
mkdir -p /opt/steam-base/package
echo publicbeta > /opt/steam-base/package/beta
touch /opt/steam-base/.steam-enable-steamrt64-client
python3 - <<'PY'
so = "/opt/steam-base/steamrt64/steamclient.so"
d = bytearray(open(so, "rb").read())
pat = bytes.fromhex("be00400800"); n = 0; i = 0
while True:
    j = d.find(pat, i)
    if j < 0:
        break
    d[j + 2] = 0; n += 1; i = j + 1
open(so, "wb").write(d)
print("base steamclient pipe2 patched:", n)
PY
ls -la /opt/steam-base/steamrt64/steam /opt/steam-base/steamrt64/reaper /opt/steam-base/steamrt64/steamclient.so
rm -rf /tmp/steamdl /tmp/apt.log
echo IMAGE_SETUP_DONE
