#!/bin/bash
set +e
S=/home/steam/.local/share/Steam
V=/persist
export DISPLAY=:99
T0=$(date +%s)
echo "=== entrypoint $(date)"
if [ -n "${SSH_PUBLIC_KEY:-}" ]; then
  mkdir -p /root/.ssh && chmod 700 /root/.ssh
  printf '%s\n' "$SSH_PUBLIC_KEY" > /root/.ssh/authorized_keys
  chmod 600 /root/.ssh/authorized_keys
fi
id steam >/dev/null 2>&1 || useradd -u 1000 -M -s /bin/bash steam
mkdir -p $V/steam-home/.local/share $V/steam-home/.steam
if [ ! -f $V/steam-home/.local/share/Steam/steam.sh ]; then
  echo "seeding steam-home from image"
  mkdir -p $V/steam-home/.local/share/Steam
  cp -a /opt/steam-base/. $V/steam-home/.local/share/Steam/
  ln -sfn /home/steam/.local/share/Steam $V/steam-home/.steam/steam
  ln -sfn /home/steam/.local/share/Steam $V/steam-home/.steam/root
  mkdir -p $V/steam-home/.local/share/Steam/compatibilitytools.d
  cp -a /opt/proton/GE-Proton10-34 $V/steam-home/.local/share/Steam/compatibilitytools.d/GE-Proton10-34
  mkdir -p $V/steam-home/.local/share/Steam/config
  cat > $V/steam-home/.local/share/Steam/config/config.vdf <<'EOS'
"InstallConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"CompatToolMapping"
				{
					"548430"
					{
						"name"		"GE-Proton10-34"
						"config"		""
						"priority"		"250"
					}
				}
			}
		}
	}
}
EOS
fi
chown steam:steam $S/config/config.vdf 2>/dev/null
[ "$(stat -c %u $S/userdata 2>/dev/null)" = "1000" ] || chown -R steam:steam $S/userdata 2>/dev/null
if [ "$(stat -c %u $V/steam-home 2>/dev/null)" != "1000" ]; then chown -R steam:steam $V/steam-home; fi
rm -rf /home/steam
ln -sfn $V/steam-home /home/steam
if [ ! -d $S/compatibilitytools.d/GE-Proton10-34 ]; then
  mkdir -p $S/compatibilitytools.d
  cp -a /opt/proton/GE-Proton10-34 $S/compatibilitytools.d/
  chown -R steam:steam $S/compatibilitytools.d
fi
if [ -d /opt/dxvk-build ] && [ -d "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine/dxvk/x86_64-windows" ]; then
  cp -f /opt/dxvk-build/d3d11.dll /opt/dxvk-build/dxgi.dll "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine/dxvk/x86_64-windows/"
  chown steam:steam "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine/dxvk/x86_64-windows/"{d3d11,dxgi}.dll
fi
if [ -f /opt/host/xinput_shm.c ] && command -v x86_64-w64-mingw32-gcc >/dev/null 2>&1; then
  mkdir -p /opt/xinput-build /tmp/xinput_defs
  if [ ! -f /opt/xinput-build/xinput1_3.dll ] || [ /opt/host/xinput_shm.c -nt /opt/xinput-build/xinput1_3.dll ]; then
    cat > /tmp/xinput_defs/xinput1_3.def <<'DEF'
LIBRARY xinput1_3.dll
EXPORTS
  XInputGetState @2
  XInputSetState @3
  XInputGetCapabilities @4
  XInputEnable @5
  XInputGetDSoundAudioDeviceGuids @6
  XInputGetBatteryInformation @7
  XInputGetKeystroke @8
  XInputGetStateEx @100
DEF
    cat > /tmp/xinput_defs/xinput1_4.def <<'DEF'
LIBRARY xinput1_4.dll
EXPORTS
  XInputGetState @2
  XInputSetState @3
  XInputGetCapabilities @4
  XInputEnable @5
  XInputGetBatteryInformation @7
  XInputGetKeystroke @8
  XInputGetAudioDeviceIds @10
  XInputGetStateEx @100
  XInputGetCapabilitiesEx @108
DEF
    cat > /tmp/xinput_defs/xinput9_1_0.def <<'DEF'
LIBRARY xinput9_1_0.dll
EXPORTS
  XInputGetCapabilities @1
  XInputGetDSoundAudioDeviceGuids @2
  XInputSetState @3
  XInputGetState @4
DEF
    for xn in xinput1_3 xinput1_4 xinput9_1_0; do
      x86_64-w64-mingw32-gcc -O2 -shared -s -o "/opt/xinput-build/${xn}.dll" /opt/host/xinput_shm.c "/tmp/xinput_defs/${xn}.def"
    done
  fi
  for sysdir in $S/steamapps/compatdata/*/pfx/drive_c/windows/system32 "$S/compatibilitytools.d/GE-Proton10-34/files/share/default_pfx/drive_c/windows/system32"; do
    if [ -d "$sysdir" ]; then
      cp -f /opt/xinput-build/xinput1_3.dll /opt/xinput-build/xinput1_4.dll /opt/xinput-build/xinput9_1_0.dll "$sysdir/"
      chown steam:steam "$sysdir/"{xinput1_3,xinput1_4,xinput9_1_0}.dll
    fi
  done
  if [ -d "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine" ]; then
    mkdir -p "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine/xinput_shm"
    cp -f /opt/xinput-build/xinput1_3.dll /opt/xinput-build/xinput1_4.dll /opt/xinput-build/xinput9_1_0.dll "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine/xinput_shm/"
    chown -R steam:steam "$S/compatibilitytools.d/GE-Proton10-34/files/lib/wine/xinput_shm"
  fi
  rm -rf /tmp/xinput_defs
fi
if [ -f /opt/host/steam_gamepad_sdl3.c ] && command -v gcc >/dev/null 2>&1; then
  mkdir -p /opt/xinput-build
  if [ ! -f /opt/xinput-build/libsteam_gamepad_sdl3.so ] || [ /opt/host/steam_gamepad_sdl3.c -nt /opt/xinput-build/libsteam_gamepad_sdl3.so ]; then
    gcc -O2 -shared -fPIC -o /opt/xinput-build/libsteam_gamepad_sdl3.so /opt/host/steam_gamepad_sdl3.c -ldl -lpthread
  fi
  if [ -d "$S/steamrt64" ]; then
    cp -f /opt/xinput-build/libsteam_gamepad_sdl3.so "$S/steamrt64/libsteam_gamepad_sdl3.so"
    chown steam:steam "$S/steamrt64/libsteam_gamepad_sdl3.so"
  fi
fi
# Keep GE-Proton10-34/proton defaults & XInput SHM DLL injection synced for all Steam games
python3 - <<'PY'
p = "/home/steam/.local/share/Steam/compatibilitytools.d/GE-Proton10-34/proton"
try:
    s = open(p, errors="replace").read()
except Exception:
    raise SystemExit(0)
orig = s
s = s.replace('os.environ.setdefault("DXVK_HEADLESS_FILE", "C:/dxvk_ring.bin")',
              'os.environ.setdefault("DXVK_HEADLESS_FILE", "Z:/dev/shm/dxvk_ring.bin")')
s = s.replace('os.environ.setdefault("WINEDLLOVERRIDES", "d3d11,dxgi=n,b")',
              'os.environ.setdefault("WINEDLLOVERRIDES", "d3d11,dxgi,xinput1_3,xinput1_4,xinput9_1_0=n,b")')
if "DXVK_HEADLESS_HZ" not in s:
    s = s.replace('os.environ.setdefault("DXVK_HEADLESS_FILE", "Z:/dev/shm/dxvk_ring.bin")',
                  'os.environ.setdefault("DXVK_HEADLESS_FILE", "Z:/dev/shm/dxvk_ring.bin")\nos.environ.setdefault("DXVK_HEADLESS_HZ", "144")')
if "PROTONFIXES_DISABLE" not in s:
    s = s.replace('os.environ.setdefault("DXVK_HEADLESS_HZ", "144")',
                  'os.environ.setdefault("DXVK_HEADLESS_HZ", "144")\nos.environ.setdefault("PROTONFIXES_DISABLE", "1")')
if 'setdefault("PROTON_USE_SDL"' not in s:
    s = s.replace('os.environ.setdefault("PROTONFIXES_DISABLE", "1")',
                  'os.environ.setdefault("PROTONFIXES_DISABLE", "1")\nos.environ.setdefault("PROTON_USE_SDL", "1")\nos.environ.setdefault("PROTON_NO_STEAMINPUT", "1")')
if 'x for x in os.environ["LD_PRELOAD"]' not in s:
    s = s.replace('os.environ.setdefault("PROTONFIXES_DISABLE", "1")',
                  'os.environ.setdefault("PROTONFIXES_DISABLE", "1")\nif "LD_PRELOAD" in os.environ:\n    os.environ["LD_PRELOAD"] = ":".join(x for x in os.environ["LD_PRELOAD"].split(":") if "libsteam_gamepad_sdl3" not in x and "gameoverlayrenderer" not in x and x)')
anchor_w = '        g_session.run_proc([g_proton.wineserver_bin, "-w"])\n'
inject_w = '        pass  # wineserver -w wait skipped: fork/exec deadlock under pv+gVisor with preloads\n'
timeout_w = ('        try:\n'
             '            subprocess.call([g_proton.wineserver_bin, "-w"], env=g_session.env, stderr=g_session.log_file, stdout=g_session.log_file, timeout=20)\n'
             '        except Exception:\n'
             '            pass\n')
if timeout_w in s:
    s = s.replace(timeout_w, inject_w, 1)
if 'wineserver_bin, "-w"], env=g_session.env' not in s and anchor_w in s:
    s = s.replace(anchor_w, inject_w, 1)
anchor_adv = "        if shutil.which('steam-runtime-launcher-interface-0') is not None:\n            adverb = ['steam-runtime-launcher-interface-0', 'proton']\n        else:\n            adverb = []\n"
if anchor_adv in s:
    s = s.replace(anchor_adv, '        adverb = []\n', 1)
anchor_run = '        rc = self.run_proc(adverb + argv + sys.argv[2:] + self.cmdlineappend)\n'
inject_run = (
    '        _cmd = adverb + argv + sys.argv[2:] + self.cmdlineappend\n'
    '        if remote_debug_proc is None:\n'
    '            sys.stdout.flush()\n'
    '            sys.stderr.flush()\n'
    '            if self.log_file is not None and hasattr(self.log_file, "fileno"):\n'
    '                os.dup2(self.log_file.fileno(), 1)\n'
    '                os.dup2(self.log_file.fileno(), 2)\n'
    '            os.execvpe(_cmd[0], _cmd, self.env)\n'
    '        rc = self.run_proc(_cmd)\n'
)
if 'os.execvpe(_cmd[0]' not in s and anchor_run in s:
    s = s.replace(anchor_run, inject_run, 1)
anchor = '                    g_session.dlloverrides[f] = "n"\n'
inject = (
    '                    g_session.dlloverrides[f] = "n"\n\n'
    '                for xf in ["xinput1_3", "xinput1_4", "xinput9_1_0"]:\n'
    '                    xsrc = os.path.join(os.path.dirname(__file__), "files", "lib", "wine", "xinput_shm", xf + ".dll")\n'
    '                    if os.path.exists(xsrc):\n'
    '                        try_copy(xsrc, "drive_c/windows/system32", prefix=self.prefix_dir, track_file=tracked_files, link_debug=False)\n'
    '                        g_session.dlloverrides[xf] = "n"\n'
)
if 'xinput_shm' not in s and anchor in s:
    s = s.replace(anchor, inject, 1)
if s != orig:
    open(p, "w").write(s)
    print("proton: synced DXVK headless + XInput SHM defaults")
PY
chown steam:steam $S/compatibilitytools.d/GE-Proton10-34/proton 2>/dev/null || true
# make sure config.vdf keeps GE-Proton10-34 as default ("0") and DRG ("548430") compat tool
python3 - <<'PY'
p = "/home/steam/.local/share/Steam/config/config.vdf"
try:
    s = open(p, errors="replace").read()
except Exception:
    raise SystemExit(0)
i = s.find('"CompatToolMapping"')
j = s.find('{', i) if i >= 0 else -1
if j >= 0:
    # Extract just the CompatToolMapping block so "0" does not match unrelated keys like "AutoUpdateWindowEnabled" "0".
    depth, k = 1, j + 1
    while k < len(s) and depth > 0:
        if s[k] == '{':
            depth += 1
        elif s[k] == '}':
            depth -= 1
        k += 1
    block = s[j:k]
    changed = False
    for appid in ("0", "548430"):
        if f'"{appid}"' not in block:
            ins = f'\n\t\t\t\t\t"{appid}"\n\t\t\t\t\t{{\n\t\t\t\t\t\t"name"\t\t"GE-Proton10-34"\n\t\t\t\t\t\t"config"\t\t""\n\t\t\t\t\t\t"priority"\t\t"250"\n\t\t\t\t\t}}\n'
            block = block[0] + ins + block[1:]
            changed = True
    if changed:
        s = s[:j] + block + s[k:]
        open(p, "w").write(s)
        print("config.vdf: updated CompatToolMapping")
PY
chown steam:steam $S/config/config.vdf 2>/dev/null
[ "$(stat -c %u $S/userdata 2>/dev/null)" = "1000" ] || chown -R steam:steam $S/userdata 2>/dev/null
mkdir -p /tmp/runtime-steam /tmp/pulse /tmp/xdg /tmp/dxvklogs /tmp/drglogs
chown steam:steam /tmp/runtime-steam; chmod 700 /tmp/runtime-steam
chmod 1777 /tmp/drglogs /tmp/dxvklogs
chmod 1777 /tmp
# desktop
DISP_RES=$(cat /persist/display_res 2>/dev/null | tr -d ' \r\n')
[ "$DISP_RES" = "1920x1080" ] || DISP_RES="1280x720"
if ! pgrep -x Xvfb >/dev/null; then
  setsid nohup Xvfb :99 -screen 0 "${DISP_RES}x24" -nolisten tcp >/tmp/xvfb.log 2>&1 </dev/null &
  for i in $(seq 1 50); do [ -S /tmp/.X11-unix/X99 ] && break; sleep 0.1; done
fi
xsetroot -solid '#121a24'
mkdir -p /root/.config/openbox /root/.config/tint2
cat > /root/.config/openbox/menu.xml <<'EOS'
<?xml version="1.0" encoding="UTF-8"?>
<openbox_menu xmlns="http://openbox.org/3.4/menu">
<menu id="root-menu" label="Openbox 3">
  <item label="Terminal (xterm)"><action name="Execute"><command>xterm -fa Monospace -fs 12</command></action></item>
  <item label="Reconfigure Openbox"><action name="Reconfigure" /></item>
</menu>
</openbox_menu>
EOS
cat > /root/.config/tint2/tint2rc <<'EOS'
panel_position = bottom center horizontal
panel_size = 100% 30
panel_margin = 0 0
panel_padding = 4 0 5
rounded = 0
border_width = 0
separator_style = empty
taskbar_mode = single_desktop
taskbar_padding = 4 2 4
taskbar_name = 0
task_centered = 0
task_maximum_size = 240 26
task_padding = 4 2
task_font = sans 9
task_font_color = #c8d2dc 100
task_active_font_color = #ffffff 100
task_icon = 0
task_text = 1
time1_format = %H:%M
time1_font = sans 10 bold
time2_format = %a %d %b
time2_font = sans 8
clock_font_color = #e6edf3 100
clock_padding = 8 2
font = sans 9
panel_background_id = 1
taskbar_background_id = 1
task_background_id = 1
background_color = #0f1822 88
EOS
pgrep -x openbox >/dev/null || { setsid nohup openbox >/tmp/openbox.log 2>&1 </dev/null & }
pgrep -x tint2 >/dev/null || { setsid nohup tint2 >/tmp/tint2.log 2>&1 </dev/null & }
# audio
pgrep -x pulseaudio >/dev/null || {
  PULSE_RUNTIME_PATH=/tmp/pulse setsid nohup pulseaudio --daemonize=no --exit-idle-time=-1 --disallow-exit --log-target=file:/tmp/pulse.log -n -L "module-null-sink sink_name=game sink_properties=device.description=Game" -L "module-native-protocol-unix auth-anonymous=1 socket=/tmp/pulse-sock" >/dev/null 2>&1 </dev/null &
  for i in $(seq 1 50); do [ -S /tmp/pulse-sock ] && break; sleep 0.1; done
}
chmod 777 /tmp/pulse-sock 2>/dev/null
mkdir -p /tmp/dxvklogs && chmod 1777 /tmp/dxvklogs
# ring painter: off by default for browser streaming (saves ~0.6 CPU cores); toggled via /tmp/ring_painter_enabled
pkill -f "ring_painter_loop.sh" 2>/dev/null
pkill -f "ring_painter" 2>/dev/null
rm -f /dev/shm/dxvk_ring.bin
cat > /usr/local/bin/ring_painter_loop.sh <<'EOS'
#!/bin/bash
while true; do
  if [ -f /tmp/ring_painter_enabled ]; then
    DISPLAY=:99 /usr/local/bin/ring_painter /dev/shm/dxvk_ring.bin "Deep Rock Galactic" 240 >> /tmp/ring_painter.log 2>&1
  fi
  sleep 1
done
EOS
chmod +x /usr/local/bin/ring_painter_loop.sh
setsid nohup /usr/local/bin/ring_painter_loop.sh >/dev/null 2>&1 </dev/null &
# stream server (auto: desktop or headless ring while DRG runs)
pkill -f "stream_server_loop.sh" 2>/dev/null
pkill -f "stream_server.py" 2>/dev/null
sleep 0.2
cat > /usr/local/bin/stream_server_loop.sh <<'EOS'
#!/bin/bash
cd /tmp
export DISPLAY=:99 STREAM_SOURCE=auto STREAM_HEADLESS_FPS=120 HEADLESS_FILE=/dev/shm/dxvk_ring.bin PULSE_SERVER=unix:/tmp/pulse-sock
while true; do
  python3 -u /opt/stream/stream_server.py >> /tmp/stream.log 2>&1
  echo "$(date) stream_server exited rc=$?, restarting in 1s" >> /tmp/stream.log
  sleep 1
done
EOS
chmod 755 /usr/local/bin/stream_server_loop.sh
setsid nohup /usr/local/bin/stream_server_loop.sh >/dev/null 2>&1 </dev/null &
# helpers
cat > /usr/local/bin/restart_steam.sh <<'EOS'
#!/bin/bash
S=/home/steam/.local/share/Steam
pkill -9 -u steam 2>/dev/null
sleep 2
pkill -9 -u steam 2>/dev/null
mkdir -p /tmp/runtime-steam; chown steam:steam /tmp/runtime-steam; chmod 700 /tmp/runtime-steam
ulimit -n 524288 2>/dev/null || true
setsid runuser -u steam -- env -u STEAM_RUNTIME HOME=/home/steam DISPLAY=:99 XDG_RUNTIME_DIR=/tmp/runtime-steam PULSE_SERVER=unix:/tmp/pulse-sock \
  LD_PRELOAD=$S/steamrt64/libsteam_gamepad_sdl3.so \
  SDL_GAMECONTROLLERCONFIG='ff0003f05e0400008e02000000007601,Xbox 360 Controller,a:b0,b:b1,x:b2,y:b3,back:b4,guide:b5,start:b6,leftstick:b7,rightstick:b8,leftshoulder:b9,rightshoulder:b10,dpup:b11,dpdown:b12,dpleft:b13,dpright:b14,leftx:a0,lefty:a1,rightx:a2,righty:a3,lefttrigger:a4,righttrigger:a5,platform:Linux,' \
  dbus-run-session -- $S/steamrt64/steam -noverifyfiles -cef-disable-gpu -cef-disable-gpu-compositing -cef-disable-dev-shm-usage -no-cef-sandbox \
  > /tmp/steam-bg.log 2>&1 < /dev/null &
EOS
chmod +x /usr/local/bin/restart_steam.sh
cat > /usr/local/bin/set_display_res.sh <<'EOS'
#!/bin/bash
set -e
case "$1" in
  720|720p|1280x720) W=1280; H=720 ;;
  1080|1080p|1920x1080) W=1920; H=1080 ;;
  *) echo "usage: $0 {720|1080}" >&2; exit 2 ;;
esac
mkdir -p /persist
printf '%dx%d\n' "$W" "$H" > /persist/display_res
python3 - "$W" "$H" <<'PY'
import os, re, sys
w, h = sys.argv[1], sys.argv[2]
p = "/home/steam/.local/share/Steam/steamapps/common/Deep Rock Galactic/FSD/Saved/Config/WindowsNoEditor/GameUserSettings.ini"
if os.path.exists(p):
    s = open(p, errors="replace").read()
    for k, v in (("ResolutionSizeX", w), ("ResolutionSizeY", h),
                 ("LastUserConfirmedResolutionSizeX", w), ("LastUserConfirmedResolutionSizeY", h)):
        if re.search(rf"^{k}=", s, re.M):
            s = re.sub(rf"^{k}=.*", f"{k}={v}", s, flags=re.M)
        else:
            s = s.rstrip() + f"\r\n{k}={v}\r\n"
    open(p, "w").write(s)
    os.chmod(p, 0o644)
    os.system(f"chown steam:steam '{p}' 2>/dev/null || true")
PY
CUR=$(DISPLAY=:99 xdpyinfo 2>/dev/null | awk '/dimensions:/ {print $2; exit}')
if [ "$CUR" = "${W}x${H}" ]; then
  echo "UNCHANGED ${W}x${H}"
  exit 0
fi
pkill -9 -f FSD-Win64-Shipping 2>/dev/null || true
pkill -9 -u steam 2>/dev/null || true
pkill -x openbox tint2 2>/dev/null || true
pkill -x Xvfb 2>/dev/null || true
for i in $(seq 1 20); do pgrep -x Xvfb >/dev/null || break; sleep 0.1; done
pkill -9 -x Xvfb 2>/dev/null || true
rm -f /tmp/.X99-lock /tmp/.X11-unix/X99 /dev/shm/dxvk_ring.bin
setsid nohup Xvfb :99 -screen 0 "${W}x${H}x24" -nolisten tcp >/tmp/xvfb.log 2>&1 </dev/null &
for i in $(seq 1 50); do [ -S /tmp/.X11-unix/X99 ] && break; sleep 0.1; done
DISPLAY=:99 xsetroot -solid '#121a24'
DISPLAY=:99 setsid nohup openbox >/tmp/openbox.log 2>&1 </dev/null &
DISPLAY=:99 setsid nohup tint2 >/tmp/tint2.log 2>&1 </dev/null &
bash /usr/local/bin/restart_steam.sh
for i in $(seq 1 50); do pgrep -u steam -f steamrt64/steam >/dev/null && break; sleep 0.1; done
echo "SWITCHED ${W}x${H}"
EOS
chmod 755 /usr/local/bin/set_display_res.sh
cat > /usr/local/bin/steam_watchdog.sh <<'EOS'
#!/bin/bash
S=/home/steam/.local/share/Steam
TARGET=$(stat -c %s /opt/reaper-src/reaper 2>/dev/null)
while true; do
  sleep 4
  # never patch or restart Steam while its self-updater is running
  if pgrep -u steam -f -- '-child-update-ui' >/dev/null 2>&1; then continue; fi
  if [ -n "$TARGET" ] && [ "$(stat -c %s $S/steamrt64/reaper 2>/dev/null)" != "$TARGET" ]; then
    cp -f /opt/reaper-src/reaper $S/steamrt64/reaper 2>/dev/null
    chown steam:steam $S/steamrt64/reaper 2>/dev/null
    chmod 755 $S/steamrt64/reaper 2>/dev/null
    echo "$(date) watchdog: reaper restored" >> /tmp/watchdog.log
  fi
  if python3 -c "
d=open('$S/steamrt64/steamclient.so','rb').read()
raise SystemExit(0 if bytes.fromhex('be00400800') in d else 1)
" 2>/dev/null; then
    python3 - <<'PY'
so = "/home/steam/.local/share/Steam/steamrt64/steamclient.so"
d = bytearray(open(so, "rb").read())
pat = bytes.fromhex("be00400800")
n = 0; i = 0
while True:
    j = d.find(pat, i)
    if j < 0: break
    d[j + 2] = 0; n += 1; i = j + 1
tmp = so + ".new"
open(tmp, "wb").write(d)
import os
os.chmod(tmp, 0o755)
os.replace(tmp, so)
print("watchdog: pipe2 patched", n, flush=True)
PY
    chown steam:steam $S/steamrt64/steamclient.so 2>/dev/null
    echo "$(date) watchdog: steamclient patched" >> /tmp/watchdog.log
    if pgrep -u steam -f steamrt64/steam >/dev/null; then
      echo "$(date) watchdog: restarting steam" >> /tmp/watchdog.log
      bash /usr/local/bin/restart_steam.sh
    fi
  fi
done
EOS
chmod +x /usr/local/bin/steam_watchdog.sh
pkill -f steam_watchdog 2>/dev/null
setsid nohup /usr/local/bin/steam_watchdog.sh >> /tmp/watchdog.log 2>&1 </dev/null &
# DRG prefix (once)
if [ ! -f $S/steamapps/compatdata/548430/version ]; then
  echo "init DRG prefix"
  mkdir -p $S/steamapps/compatdata/548430
  chown -R steam:steam $S/steamapps
  runuser -u steam -- env -u STEAM_RUNTIME HOME=/home/steam DISPLAY=:99 XDG_RUNTIME_DIR=/tmp/runtime-steam \
    STEAM_COMPAT_CLIENT_INSTALL_PATH=$S STEAM_COMPAT_DATA_PATH=$S/steamapps/compatdata/548430 SteamAppId=548430 SteamGameId=548430 \
    PROTON_USE_XALIA=0 PROTON_LOG=1 PROTON_LOG_DIR=/tmp/drglogs WINEDEBUG=-all \
    PATH=$S/compatibilitytools.d/GE-Proton10-34/files/bin:$PATH timeout 150 $S/compatibilitytools.d/GE-Proton10-34/proton getcompatpath /tmp > /tmp/drg-prefix-init.log 2>&1
  # "getcompatpath" builds the prefix like "run" but skips Wine's steam.exe helper. "run" starts
  # steam.exe, which needs a logged-in Steam client; on a fresh volume Steam is still at the login
  # screen, so it failed with an "Assertion failed ... steamclient_main.c" dialog.
  echo "prefix init rc=$?"
fi
# DRG: DX11 + dxvk.conf + vcredist marks + persistent logs
G="$S/steamapps/common/Deep Rock Galactic/FSD"
mkdir -p "$G/Binaries/Win64"
printf 'd3d11.relaxedBarriers = True\n' > "$G/Binaries/Win64/dxvk.conf"
chown steam:steam "$G/Binaries/Win64/dxvk.conf" 2>/dev/null || true
python3 - <<'PY'
import os
S = "/home/steam/.local/share/Steam"
# Force Direct3D 11 so game uses DXVK (headless ring). DX12/vkd3d-producer bypasses the ring.
p = S + "/steamapps/common/Deep Rock Galactic/FSD/Saved/Config/WindowsNoEditor/GameUserSettings.ini"
try:
    s = open(p, errors="replace").read()
except Exception:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    s = ""
if "bUseD3D12InGame=" in s:
    s2 = s.replace("bUseD3D12InGame=True", "bUseD3D12InGame=False")
else:
    s2 = s.rstrip() + "\r\n\r\n[D3DRHIPreference]\r\nbUseD3D12InGame=False\r\n"
if s2 != s:
    open(p, "w").write(s2)
    os.chmod(p, 0o644)
    print("DRG: set DX11")
# DRG LaunchOptions: -disablemodding (mod.io hang), ring in /dev/shm, 144 Hz pacing, DXVK log in /tmp/dxvklogs.
import glob, re
opts = "WINEDLLOVERRIDES=d3d11,dxgi,xinput1_3,xinput1_4,xinput9_1_0=n,b PROTON_USE_XALIA=0 PROTON_USE_SDL=1 PROTON_NO_STEAMINPUT=1 DXVK_HEADLESS=1 DXVK_HEADLESS_FILE=Z:/dev/shm/dxvk_ring.bin DXVK_HEADLESS_HZ=144 DXVK_LOG_LEVEL=info DXVK_LOG_PATH=Z:/tmp/dxvklogs %command% -disablemodding"

def _match_brace(s, open_idx):
    depth = 1
    j = open_idx + 1
    while j < len(s) and depth > 0:
        if s[j] == '{':
            depth += 1
        elif s[j] == '}':
            depth -= 1
        j += 1
    return j

def _patch_apps_block(block):
    m = re.search(r'("548430"\s*\{\n)(\s*)', block)
    if m:
        indent = m.group(2)
        rest = block[m.end():]
        if '"UseSteamControllerConfig"' in rest[:240]:
            rest2 = re.sub(r'("UseSteamControllerConfig"\s+)"[^"]*"', r'\1"0"', rest, count=1)
            return block[:m.end()] + rest2
        return block[:m.end()] + '"UseSteamControllerConfig"\t\t"0"\n' + indent + rest
    close = block.rfind('}')
    return block[:close].rstrip() + '\n\t\t"548430"\n\t\t{\n\t\t\t"UseSteamControllerConfig"\t\t"0"\n\t\t}\n\t}'

def _patch_root_apps(c):
    m = re.search(r'"UserLocalConfigStore"\s*\{', c)
    if not m:
        return c
    root_open = c.find('{', m.start())
    root_end = _match_brace(c, root_open)
    body = c[root_open + 1:root_end - 1]
    depth = 0
    i = 0
    apps_pos = -1
    apps_open = -1
    while i < len(body):
        ch = body[i]
        if ch == '"':
            j = i + 1
            while j < len(body):
                if body[j] == '\\':
                    j += 2
                    continue
                if body[j] == '"':
                    break
                j += 1
            key = body[i + 1:j]
            k = j + 1
            while k < len(body) and body[k] in ' \t\r\n':
                k += 1
            if depth == 0 and key == 'apps' and k < len(body) and body[k] == '{':
                apps_pos = i
                apps_open = k
                break
            i = j + 1
            continue
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
        i += 1
    if apps_pos >= 0:
        apps_end = _match_brace(body, apps_open)
        block = body[apps_pos:apps_end]
        new_body = body[:apps_pos] + _patch_apps_block(block) + body[apps_end:]
    else:
        new_body = ('\n\t"apps"\n\t{\n\t\t"548430"\n\t\t{\n'
                    '\t\t\t"UseSteamControllerConfig"\t\t"0"\n'
                    '\t\t}\n\t}\n') + body
    return c[:root_open + 1] + new_body + c[root_end - 1:]

for lc in glob.glob(S + "/userdata/*/config/localconfig.vdf"):
    try:
        c = open(lc, errors="replace").read()
    except Exception:
        c = ""
    if not c:
        continue
    c_orig = c
    if '"LaunchOptions"' in c and ('"' + opts + '"') not in c:
        c = re.sub(r'("LaunchOptions"\s+)"[^"]*"', lambda m: m.group(1) + '"' + opts + '"', c)
    # Disable Steam Input per-app for DRG (root apps section).
    c = _patch_root_apps(c)
    if c != c_orig:
        open(lc, "w").write(c)
        os.chmod(lc, 0o644)
        print("DRG: normalized", lc)
# Mark vcredist installers as done so the Steam install-script evaluator skips them
# (vc_redist.x64.exe kills the gVisor container).
reg = S + "/steamapps/compatdata/548430/pfx/system.reg"
try:
    r = open(reg, errors="replace").read()
except Exception:
    r = ""
added = 0
sep = chr(92) * 2
for view in ("", "Wow6432Node" + sep):
    for ver, x86, x64 in (("2015", "x86 Update 3 14.0.24215.0", "x64 Update 3 14.0.24215.0"),
                          ("2019", "x86 14.28.29334.0", "x64 14.28.29334.0")):
        key = "[Software" + sep + view + sep.join(["Valve", "Steam", "Apps", "CommonRedist", "vcredist", ver]) + "]"
        vals = ['"' + x86 + '"=dword:00000001', '"' + x64 + '"=dword:00000001']
        i = r.find(key)
        if i < 0:
            r += "\n" + key + "\n" + "\n".join(vals) + "\n"
            added += 1
            continue
        j = r.find("[", i + len(key))
        if j < 0:
            j = len(r)
        miss = [v for v in vals if v not in r[i:j]]
        if miss:
            r = r[:j].rstrip("\n") + "\n" + "\n".join(miss) + "\n" + r[j:]
            added += 1
if added and r:
    open(reg, "w").write(r)
    print("DRG: vcredist marks added (%d keys)" % added)
PY
chown -R steam:steam "$G/Saved/Config" 2>/dev/null
# The DRG tweaks above run as root and can create the game folders before Steam
# installs the game (fresh volume). Hand them back, or Steam fails with
# "Install folder not writable (Disk write failure)" and cloud sync fails.
find "$S/steamapps" -xdev -user root -exec chown -h steam:steam {} + 2>/dev/null
mkdir -p /persist/logs
chown steam:steam /persist/logs 2>/dev/null
chmod 1777 /persist/logs 2>/dev/null
rm -rf /tmp/drglogs
ln -sfn /persist/logs /tmp/drglogs
# start steam
if ! pgrep -u steam -f steamrt64/steam >/dev/null; then
  bash /usr/local/bin/restart_steam.sh
  for i in $(seq 1 50); do pgrep -u steam -f steamrt64/steam >/dev/null && break; sleep 0.1; done
fi
echo "ENTRYPOINT_DONE steam_home=$(readlink /home/steam) pid=$(pgrep -u steam -f steamrt64/steam | head -1) boot_seconds=$(( $(date +%s) - T0 ))"
