"""Option C streaming test bed: NVENC H.264 -> binary WebSocket -> browser WebCodecs.

Run standalone on the container over SSH:
    python3 stream_server.py            # listens on 0.0.0.0:8000
Then open the tunnel URL (or ssh -L 8000:localhost:8000) in Chrome.

Wire format (binary WebSocket message):
    byte 0      flags (bit 0 = keyframe, bit 1 = audio)
    bytes 1..8  timestamp in microseconds, little-endian uint64
    bytes 9..   H.264 Annex-B access unit (bit 0), or PCM s16le 48 kHz stereo (bit 1)
"""

import asyncio
import ctypes
import errno
import fractions
import gc
import glob
import hmac
import json
import mmap
import os
import re
import struct
import subprocess
import sys
import threading
import time

DISPLAY = os.environ.get("DISPLAY", ":99")


def run_xtest_helper():
    """Low-latency X11 XTest input injector reading line commands from stdin."""
    x11 = ctypes.CDLL("libX11.so.6")
    xtst = ctypes.CDLL("libXtst.so.6")

    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.restype = ctypes.c_int
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XFlush.restype = ctypes.c_int
    x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XGetInputFocus.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int)
    ]
    x11.XGetInputFocus.restype = ctypes.c_int
    x11.XSetInputFocus.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong
    ]
    x11.XSetInputFocus.restype = ctypes.c_int

    err_cb_t = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    err_cb = err_cb_t(lambda _dpy, _ev: 0)
    x11.XSetErrorHandler.argtypes = [err_cb_t]
    x11.XSetErrorHandler.restype = ctypes.c_void_p
    x11.XSetErrorHandler(err_cb)

    xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    xtst.XTestFakeKeyEvent.restype = ctypes.c_int
    xtst.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    xtst.XTestFakeButtonEvent.restype = ctypes.c_int
    xtst.XTestFakeMotionEvent.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong
    ]
    xtst.XTestFakeMotionEvent.restype = ctypes.c_int
    xtst.XTestFakeRelativeMotionEvent.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_ulong
    ]
    xtst.XTestFakeRelativeMotionEvent.restype = ctypes.c_int

    dpy = None
    for _ in range(20):
        dpy = x11.XOpenDisplay(DISPLAY.encode())
        if dpy:
            break
        time.sleep(0.1)
    if not dpy:
        raise SystemExit(f"xtest helper: cannot open DISPLAY={DISPLAY}")

    keycode_cache = {}
    held_keycodes = set()
    held_buttons = set()

    def get_keycode(name: str) -> int:
        kc = keycode_cache.get(name)
        if kc is None:
            sym = x11.XStringToKeysym(name.encode("ascii", "ignore"))
            kc = int(x11.XKeysymToKeycode(dpy, sym)) if sym else 0
            keycode_cache[name] = kc
        return kc

    def release_all():
        for kc in list(held_keycodes):
            xtst.XTestFakeKeyEvent(dpy, kc, 0, 0)
        held_keycodes.clear()
        for btn in list(held_buttons):
            xtst.XTestFakeButtonEvent(dpy, btn, 0, 0)
        held_buttons.clear()

    try:
        cur_focus = ctypes.c_ulong(0)
        revert_to = ctypes.c_int(0)
        while True:
            raw = sys.stdin.readline()
            if not raw:
                break
            parts = raw.strip().split()
            if not parts:
                continue
            op = parts[0]
            try:
                if op == "r" and len(parts) == 3:
                    dx, dy = int(parts[1]), int(parts[2])
                    if dx or dy:
                        xtst.XTestFakeRelativeMotionEvent(dpy, dx, dy, 0)
                elif op == "m" and len(parts) == 3:
                    xtst.XTestFakeMotionEvent(dpy, -1, int(parts[1]), int(parts[2]), 0)
                elif op == "b" and len(parts) == 3:
                    down = int(parts[1]) != 0
                    btn = int(parts[2])
                    if 1 <= btn <= 9:
                        if down and btn not in held_buttons:
                            held_buttons.add(btn)
                            xtst.XTestFakeButtonEvent(dpy, btn, 1, 0)
                        elif not down and btn in held_buttons:
                            held_buttons.discard(btn)
                            xtst.XTestFakeButtonEvent(dpy, btn, 0, 0)
                elif op == "w" and len(parts) == 3:
                    btn = int(parts[1])
                    n = max(1, min(5, int(parts[2])))
                    if 4 <= btn <= 7:
                        for _ in range(n):
                            xtst.XTestFakeButtonEvent(dpy, btn, 1, 0)
                            xtst.XTestFakeButtonEvent(dpy, btn, 0, 0)
                elif op == "k" and len(parts) == 3:
                    down = int(parts[1]) != 0
                    kc = get_keycode(parts[2])
                    if kc:
                        if down and kc not in held_keycodes:
                            held_keycodes.add(kc)
                            xtst.XTestFakeKeyEvent(dpy, kc, 1, 0)
                        elif not down and kc in held_keycodes:
                            held_keycodes.discard(kc)
                            xtst.XTestFakeKeyEvent(dpy, kc, 0, 0)
                elif op == "f" and len(parts) == 2:
                    wid = int(parts[1], 0)
                    if wid > 0:
                        x11.XGetInputFocus(dpy, ctypes.byref(cur_focus), ctypes.byref(revert_to))
                        if cur_focus.value != wid:
                            x11.XSetInputFocus(dpy, wid, 1, 0)
                elif op == "x":
                    release_all()
            except ValueError:
                continue
            x11.XFlush(dpy)
    finally:
        release_all()
        x11.XFlush(dpy)
        x11.XCloseDisplay(dpy)


if __name__ == "__main__" and "--xtest-helper" in sys.argv:
    run_xtest_helper()
    raise SystemExit(0)

import numpy as np

W, H, FPS = 1280, 720, int(os.environ.get("STREAM_FPS", "60"))
BITRATE = int(os.environ.get("STREAM_BITRATE", "20000000"))  # default; browser settings override
GOP = FPS  # keyframe every 1 s (pattern only)
# NVENC presets for the browser "quality" setting (all ULL tuned, no B-frames).
NV_PRESETS = {"fast": "p2", "balanced": "p4", "quality": "p4"}
NV_SPATIAL_AQ = {"fast": False, "balanced": False, "quality": True}
LAG_EXTRA_MS = int(os.environ.get("STREAM_LAG_MS", "120"))  # skip encoding when video in flight grows this much
HFPS = int(os.environ.get("STREAM_HEADLESS_FPS", os.environ.get("STREAM_FPS", "120")))
SOURCE = os.environ.get("STREAM_SOURCE", "x11")  # "x11", "pattern", "headless" or "auto"
HEADLESS_FILE = os.environ.get("HEADLESS_FILE", "/dev/shm/dxvk_ring.bin")
HEADLESS_MAGIC = 0x52485844  # 'DXHR'
RING_HDR = 4096
SLOT_HDR = 4096
FLAG_AUDIO = 2
AUDIO_ENABLED = os.environ.get("STREAM_AUDIO", "1") == "1"
AUDIO_SOCKET = os.environ.get("PULSE_SERVER", "unix:/tmp/pulse-sock")
AUDIO_DEVICE = os.environ.get("AUDIO_DEVICE", "game.monitor")
AUDIO_RATE, AUDIO_CH = 48000, 2
AUDIO_CHUNK = 3840  # 20 ms of s16le stereo
GAMEPAD_FILE = os.environ.get("GAMEPAD_FILE", "/dev/shm/gamepad_state.bin")
GAMEPAD_MAGIC = 0x44504758  # "XGPD"
GAMEPAD_SHM_SIZE = 4096
GAMEPAD_SLOTS = 4
SHM_FLAG_OVERLAY_ACTIVE = 1

HTML = r"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Modal stream test</title>
<style>
  html, body { margin: 0; background: #111; color: #ddd; font: 14px system-ui, sans-serif; }
  #wrap { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 12px; }
  canvas { width: min(96vw, 1280px); aspect-ratio: 16 / 9; background: #000; outline: none; }
  #stage { position: relative; display: flex; justify-content: center; align-items: center; }
  #stage:fullscreen { width: 100vw; height: 100vh; background: #000; }
  #stage:fullscreen canvas { width: 100vw; height: 100vh; aspect-ratio: auto; object-fit: contain; }
  #hud { position: absolute; top: 6px; left: 6px; padding: 3px 8px; background: rgba(0,0,0,.6);
         color: #ffd24a; font: 12px system-ui, sans-serif; border-radius: 4px; pointer-events: none; }
  #hud:empty { display: none; }
  #stats { font-variant-numeric: tabular-nums; }
  #controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; font-size: 13px; }
  #controls label { display: inline-flex; align-items: center; gap: 4px; color: #bbb; }
  select { background: #262626; color: #eee; border: 1px solid #444; padding: 4px 6px; border-radius: 4px; }
  button { background: #333; color: #ddd; border: 0; padding: 6px 12px; border-radius: 4px; cursor: pointer; }
  button:hover { background: #444; }
</style>
</head>
<body>
<div id="wrap">
  <div id="stage"><canvas id="c" width="1280" height="720"></canvas><div id="hud"></div></div>
  <div id="stats">connecting...</div>
  <div id="controls">
    <button id="game">Game mode (fullscreen + mouse lock)</button>
    <button id="toggleview" type="button">Switch to Steam / Desktop</button>
    <label>Bitrate
      <select id="bitrate">
        <option value="6000000">6 Mbps</option>
        <option value="10000000">10 Mbps</option>
        <option value="15000000">15 Mbps</option>
        <option value="20000000" selected>20 Mbps</option>
        <option value="30000000">30 Mbps</option>
        <option value="40000000">40 Mbps</option>
        <option value="50000000">50 Mbps</option>
      </select>
    </label>
    <label>Quality
      <select id="preset">
        <option value="fast">Fast</option>
        <option value="balanced" selected>Balanced</option>
        <option value="quality">High</option>
      </select>
    </label>
    <label>FPS
      <select id="fps">
        <option value="0" selected>Max</option>
        <option value="60">60</option>
        <option value="90">90</option>
        <option value="120">120</option>
      </select>
    </label>
    <label>Stream
      <select id="scale">
        <option value="0" selected>Native</option>
        <option value="720">720p</option>
        <option value="1080">1080p</option>
      </select>
    </label>
    <label>Display/Game
      <select id="dispres">
        <option value="720">720p (1280x720)</option>
        <option value="1080">1080p (1920x1080)</option>
      </select>
      <button id="applyres" type="button">Apply</button>
    </label>
    <label><input type="checkbox" id="painter"> Steam RP mirror</label>
    <button id="reconnect" style="display:none">Reconnect</button>
  </div>
  <div id="gmstate" style="font-size:12px;color:#aaa">Game mode: off. In Game mode, Esc goes to the game. To leave: Shift+Esc (or hold Esc 2 s).</div>
  <div id="gpstate" style="font-size:12px;color:#aaa">Controller: none (press any button)</div>
</div>
<script>
const canvas = document.getElementById("c");
const ctx = canvas.getContext("2d", { alpha: false, desynchronized: true }) || canvas.getContext("2d");
const statsEl = document.getElementById("stats");
const reconnectBtn = document.getElementById("reconnect");
const bitrateSel = document.getElementById("bitrate");
const presetSel = document.getElementById("preset");
const fpsSel = document.getElementById("fps");
const scaleSel = document.getElementById("scale");
const dispresSel = document.getElementById("dispres");
const applyResBtn = document.getElementById("applyres");
const painterChk = document.getElementById("painter");
const toggleViewBtn = document.getElementById("toggleview");

fetch("/api/painter").then(r => r.json()).then(j => { painterChk.checked = !!j.enabled; }).catch(() => {});
painterChk.addEventListener("change", async () => {
  const want = painterChk.checked;
  try {
    const r = await fetch("/api/painter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: want }),
    });
    const j = await r.json();
    painterChk.checked = !!j.enabled;
  } catch (_) { painterChk.checked = !want; }
});

for (const [el, k] of [[bitrateSel, "ms_bitrate"], [presetSel, "ms_preset"], [fpsSel, "ms_fps"], [scaleSel, "ms_scale"]]) {
  const v = localStorage.getItem(k);
  if (v !== null && [...el.options].some(o => o.value === v)) el.value = v;
}

let decoder = null;
let activeCodec = "";
let waitingKey = true;
let ws = null;
let frames = 0, bytes = 0, lastStatsT = performance.now(), lastFrameT = 0;
let fps = 0, kbps = 0, dropCount = 0;
let lastKeyframeReq = 0, lastAckT = 0;
let clockOffsetUs = null;   // server_us - client_us
let latEmaMs = null, latMinMs = null;
let streamInfo = "";

function setStats(text) { statsEl.textContent = text; }
function clientNowUs() { return (performance.timeOrigin + performance.now()) * 1000; }

function currentCfg() {
  return {
    t: "cfg",
    bitrate: Number(bitrateSel.value),
    preset: presetSel.value,
    fps: Number(fpsSel.value),
    scale: Number(scaleSel.value),
  };
}
function sendCfg() {
  localStorage.setItem("ms_bitrate", bitrateSel.value);
  localStorage.setItem("ms_preset", presetSel.value);
  localStorage.setItem("ms_fps", fpsSel.value);
  localStorage.setItem("ms_scale", scaleSel.value);
  if (ws && ws.readyState === 1) ws.send(JSON.stringify(currentCfg()));
}
for (const el of [bitrateSel, presetSel, fpsSel, scaleSel]) el.addEventListener("change", sendCfg);

applyResBtn.onclick = async () => {
  const mode = dispresSel.value === "1080" ? "1080p" : "720p";
  if (!confirm(`Switch container display & DRG resolution to ${mode}? This restarts Steam/game (~5 s). SSH stays up.`)) return;
  applyResBtn.disabled = true;
  applyResBtn.textContent = "Applying...";
  try {
    const r = await fetch("/api/display", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });
    const j = await r.json();
    if (!r.ok || !j.ok) throw new Error(j.error || ("HTTP " + r.status));
    streamInfo = `display set to ${j.w}x${j.h}`;
  } catch (e) {
    alert("Display change failed: " + (e && e.message || e));
  } finally {
    applyResBtn.disabled = false;
    applyResBtn.textContent = "Apply";
  }
};

let syncingClock = false;
async function syncClock() {
  if (syncingClock) return;
  syncingClock = true;
  let best = null;
  for (let i = 0; i < 4; i++) {
    const t0 = clientNowUs();
    try {
      const r = await fetch("/time", { cache: "no-store" });
      const j = await r.json();
      const t1 = clientNowUs();
      const rtt = t1 - t0;
      const off = j.us - (t0 + rtt / 2);
      if (!best || rtt < best.rtt) best = { rtt, off };
    } catch (e) { break; }
    await new Promise(r => setTimeout(r, 30));
  }
  if (best) clockOffsetUs = best.off;
  syncingClock = false;
}
setInterval(syncClock, 10000);

function extractAvcCodec(u8) {
  const n = u8.length;
  for (let i = 0; i + 6 < n; i++) {
    if (u8[i] === 0 && u8[i + 1] === 0) {
      let hdr = -1;
      if (u8[i + 2] === 1) hdr = i + 3;
      else if (u8[i + 2] === 0 && i + 7 < n && u8[i + 3] === 1) hdr = i + 4;
      if (hdr > 0 && (u8[hdr] & 0x1F) === 7 && hdr + 3 < n) {
        const h2 = (v) => v.toString(16).padStart(2, "0");
        return "avc1." + h2(u8[hdr + 1]) + h2(u8[hdr + 2]) + h2(u8[hdr + 3]);
      }
    }
  }
  return null;
}

function makeDecoder(codecStr) {
  const d = new VideoDecoder({
    output: (frame) => {
      const fw = frame.displayWidth || frame.codedWidth;
      const fh = frame.displayHeight || frame.codedHeight;
      if (fw && fh && (canvas.width !== fw || canvas.height !== fh)) {
        canvas.width = fw;
        canvas.height = fh;
      }
      ctx.drawImage(frame, 0, 0, canvas.width, canvas.height);
      const now = performance.now();
      if (ws && ws.readyState === 1 && frame.timestamp && now - lastAckT >= 25) {
        lastAckT = now;
        ws.send(JSON.stringify({ t: "ack", ts: Number(frame.timestamp) }));
      }
      if (clockOffsetUs !== null && frame.timestamp) {
        const lat = (clientNowUs() + clockOffsetUs - Number(frame.timestamp)) / 1000;
        if (lat >= 0 && lat < 5000) {
          latEmaMs = latEmaMs === null ? lat : latEmaMs * 0.9 + lat * 0.1;
          latMinMs = latMinMs === null ? lat : Math.min(latMinMs, lat);
        }
      }
      frame.close();
      frames++;
      lastFrameT = now;
    },
    error: (e) => {
      console.error("decoder error", e);
      activeCodec = "";
      waitingKey = true;
      try { d.close(); } catch (_) {}
      if (decoder === d) decoder = null;
    },
  });
  d.configure({
    codec: codecStr,
    optimizeForLatency: true,
    hardwareAcceleration: "prefer-hardware",
    avc: { format: "annexb" },
  });
  return d;
}

setInterval(() => {
  const now = performance.now();
  const dt = (now - lastStatsT) / 1000;
  fps = frames / dt;
  kbps = (bytes * 8 / 1000) / dt;
  frames = 0; bytes = 0; lastStatsT = now;
  const age = lastFrameT ? Math.round(now - lastFrameT) : -1;
  const lat = latEmaMs === null ? "-" : `${latEmaMs.toFixed(0)} ms (min ${latMinMs.toFixed(0)})`;
  const ast = audioCtx ? `${audioRate}/s ${audioCtx.state}` : "off";
  const src = streamInfo ? `${streamInfo} | ` : "";
  setStats(`${src}fps ${fps.toFixed(1)} | ${(kbps / 1000).toFixed(1)} Mbps | resyncs ${dropCount} | server→screen ${lat} | last frame ${age} ms ago | queue ${decoder ? decoder.decodeQueueSize : "-"} | audio ${ast}`);
}, 1000);

// ---------- audio: PCM s16le 48 kHz stereo frames -> Web Audio ----------
let audioCtx = null, audioGain = null, nextAudioT = 0, audioChunks = 0, audioRate = 0;
function ensureAudio() {
  if (!audioCtx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    audioCtx = new AC({ sampleRate: 48000, latencyHint: "interactive" });
    audioGain = audioCtx.createGain();
    audioGain.gain.value = 0.7;
    audioGain.connect(audioCtx.destination);
  }
  if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {});
  return audioCtx;
}
document.addEventListener("pointerdown", ensureAudio, { capture: true });
window.addEventListener("keydown", ensureAudio, { capture: true });

function playPcm(payload) {
  const ac = ensureAudio();
  if (!ac) return;
  audioChunks++;
  if (ac.state !== "running") return;
  const n = payload.byteLength >> 2;
  if (!n) return;
  const now = ac.currentTime;
  if (nextAudioT < now) nextAudioT = now + 0.03;
  if (nextAudioT > now + 0.15) return; // drop if behind
  const ab = ac.createBuffer(2, n, 48000);
  const L = ab.getChannelData(0), R = ab.getChannelData(1);
  const dv = new DataView(payload.buffer, payload.byteOffset, payload.byteLength);
  for (let i = 0; i < n; i++) {
    L[i] = dv.getInt16(i * 4, true) / 32768;
    R[i] = dv.getInt16(i * 4 + 2, true) / 32768;
  }
  const src = ac.createBufferSource();
  src.buffer = ab;
  src.connect(audioGain);
  src.start(nextAudioT);
  nextAudioT += n / 48000;
}
setInterval(() => { audioRate = audioChunks; audioChunks = 0; }, 1000);

let reconnTimer = null, reconnDelay = 800, lastStreamKey = "";

async function connect() {
  if (reconnTimer) { clearTimeout(reconnTimer); reconnTimer = null; }
  if (ws) { try { ws.onclose = null; ws.close(); } catch (_) {} ws = null; }
  waitingKey = true;
  reconnectBtn.style.display = "none";
  syncClock();
  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  ws = new WebSocket(proto + location.host + "/ws");
  ws.binaryType = "arraybuffer";

  ws.onopen = () => {
    reconnDelay = 800;
    reconnectBtn.style.display = "none";
    setStats("connected, waiting for keyframe...");
    sendCfg();
    for (const k of heldKeys) sendInput({ t: "kd", k });
    for (const b of heldButtons) sendInput({ t: "mb", b, d: 1 });
    pollGamepads(true);
  };

  ws.onmessage = (ev) => {
    if (typeof ev.data === "string") {
      try {
        const m = JSON.parse(ev.data);
        if (m.t === "info") {
          curSource = m.source || "x11";
          overlaySource = (curSource === "x11");
          if (toggleViewBtn) {
            toggleViewBtn.textContent = (curSource === "headless") ? "Switch to Steam / Desktop" : "Back to Game";
          }
          if (overlaySource && document.pointerLockElement === canvas) {
            // Steam Big Picture/UI: release pointer lock so absolute mouse clicks work there.
            document.exitPointerLock();
          }
          const sk = `${m.source}:${m.w}x${m.h}`;
          if (lastStreamKey && sk !== lastStreamKey) {
            if (decoder) { try { decoder.close(); } catch (_) {} decoder = null; }
            activeCodec = "";
            waitingKey = true;
          }
          lastStreamKey = sk;
          streamInfo = `${m.source} ${m.w}x${m.h}`;
          if (m.display_h === 720 || m.display_h === 1080) dispresSel.value = String(m.display_h);
        } else if (m.t === "rumble") {
          const pads = navigator.getGamepads ? navigator.getGamepads() : [];
          const gp = pads[m.i];
          const va = gp && gp.vibrationActuator;
          if (va && va.playEffect) {
            const strong = Math.max(0, Math.min(1, (m.l || 0) / 65535));
            const weak = Math.max(0, Math.min(1, (m.r || 0) / 65535));
            if (strong === 0 && weak === 0) {
              if (va.reset) va.reset().catch(() => {});
            } else {
              va.playEffect("dual-rumble", {
                startDelay: 0, duration: 250, strongMagnitude: strong, weakMagnitude: weak,
              }).catch(() => {});
            }
          }
        }
      } catch (_) {}
      return;
    }
    const buf = ev.data;
    if (buf.byteLength < 10) return;
    const dv = new DataView(buf);
    const flags = dv.getUint8(0);
    const tsUs = Number(dv.getBigUint64(1, true));
    const payload = new Uint8Array(buf, 9);
    if (flags & 2) { playPcm(payload); return; }
    bytes += buf.byteLength;
    const isKey = (flags & 1) !== 0;

    if (waitingKey) {
      if (!isKey) {
        if (ws.readyState === 1 && performance.now() - lastKeyframeReq > 500) {
          lastKeyframeReq = performance.now();
          ws.send(JSON.stringify({ t: "key" }));
        }
        return;
      }
      waitingKey = false;
    }
    if (isKey) {
      const want = extractAvcCodec(payload) || activeCodec || "avc1.640033";
      if (!decoder || decoder.state === "closed" || want !== activeCodec) {
        if (decoder) { try { decoder.close(); } catch (_) {} }
        activeCodec = want;
        decoder = makeDecoder(want);
      }
    }
    if (!decoder || decoder.state === "closed") { waitingKey = true; return; }
    // Never drop single P-frames (breaks reference chain). Only resync on a clean IDR if queue builds up.
    if (decoder.decodeQueueSize > 12) {
      dropCount++;
      try { decoder.close(); } catch (_) {}
      decoder = null;
      activeCodec = "";
      waitingKey = true;
      if (ws.readyState === 1) ws.send(JSON.stringify({ t: "key" }));
      return;
    }

    try {
      decoder.decode(new EncodedVideoChunk({
        type: isKey ? "key" : "delta",
        timestamp: tsUs,
        data: payload,
      }));
    } catch (e) {
      console.error("decode enqueue failed", e);
      activeCodec = "";
      waitingKey = true;
    }
  };

  ws.onclose = () => {
    if (decoder) { try { decoder.close(); } catch (_) {} decoder = null; }
    activeCodec = "";
    waitingKey = true;
    lastStreamKey = "";
    reconnectBtn.style.display = "inline-block";
    const sec = (reconnDelay / 1000).toFixed(1);
    setStats(`disconnected — reconnecting in ${sec} s...`);
    reconnTimer = setTimeout(() => { reconnTimer = null; connect(); }, reconnDelay);
    reconnDelay = Math.min(3000, Math.round(reconnDelay * 1.5));
  };
  ws.onerror = (e) => console.error("ws error", e);
}

reconnectBtn.onclick = () => {
  if (reconnTimer) { clearTimeout(reconnTimer); reconnTimer = null; }
  reconnDelay = 800;
  if (decoder) { try { decoder.close(); } catch (_) {} decoder = null; }
  activeCodec = "";
  waitingKey = true;
  lastStreamKey = "";
  connect();
};

// ---------- input: keyboard + mouse -> JSON over the same WebSocket ----------
const KEYMAP = {
  Escape: "Escape", Backquote: "grave", Minus: "minus", Equal: "equal", Backspace: "BackSpace",
  Tab: "Tab", BracketLeft: "bracketleft", BracketRight: "bracketright", Backslash: "backslash",
  CapsLock: "Caps_Lock", Semicolon: "semicolon", Quote: "apostrophe", Enter: "Return",
  ShiftLeft: "Shift_L", ShiftRight: "Shift_R", Comma: "comma", Period: "period", Slash: "slash",
  ControlLeft: "Control_L", ControlRight: "Control_R", AltLeft: "Alt_L", AltRight: "Alt_R",
  MetaLeft: "Super_L", MetaRight: "Super_R", Space: "space", Insert: "Insert", Delete: "Delete",
  Home: "Home", End: "End", PageUp: "Page_Up", PageDown: "Page_Down",
  ArrowUp: "Up", ArrowDown: "Down", ArrowLeft: "Left", ArrowRight: "Right",
  IntlBackslash: "less", Pause: "Pause", ScrollLock: "Scroll_Lock", PrintScreen: "Print", ContextMenu: "Menu",
  NumLock: "Num_Lock", NumpadDivide: "KP_Divide", NumpadMultiply: "KP_Multiply",
  NumpadSubtract: "KP_Subtract", NumpadAdd: "KP_Add", NumpadEnter: "KP_Enter", NumpadDecimal: "KP_Decimal",
};
for (let i = 1; i <= 12; i++) KEYMAP["F" + i] = "F" + i;
for (let i = 0; i < 10; i++) { KEYMAP["Digit" + i] = String(i); KEYMAP["Numpad" + i] = "KP_" + i; }
for (const ch of "ABCDEFGHIJKLMNOPQRSTUVWXYZ") KEYMAP["Key" + ch] = ch.toLowerCase();

function xkey(code, key) {
  if (KEYMAP[code]) return KEYMAP[code];
  if (key && key.length === 1) return key;
  return null;
}
function sendInput(obj) {
  if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj));
}
canvas.tabIndex = 0;
function canvasCoords(e) {
  const r = canvas.getBoundingClientRect();
  return [
    Math.round((e.clientX - r.left) * canvas.width / r.width),
    Math.round((e.clientY - r.top) * canvas.height / r.height),
  ];
}

let pendingMove = null, moveScheduled = false;
let relX = 0, relY = 0, relTimer = null, lastRelSent = 0;
function flushRel(force) {
  if (relTimer) { clearTimeout(relTimer); relTimer = null; }
  const now = performance.now();
  const wait = force ? 0 : Math.max(0, 4 - (now - lastRelSent));
  if (wait > 0) {
    relTimer = setTimeout(() => flushRel(true), wait);
    return;
  }
  const dx = Math.trunc(relX), dy = Math.trunc(relY);
  relX -= dx; relY -= dy;
  if (dx || dy) {
    lastRelSent = now;
    sendInput({ t: "mr", dx, dy });
  }
}
canvas.addEventListener("mousemove", (e) => {
  if (document.pointerLockElement === canvas) {
    // Raw 1:1 relative mouse in Pointer Lock (no canvas/window scale distortion).
    relX += e.movementX || 0;
    relY += e.movementY || 0;
    flushRel(false);
    return;
  }
  if (gameMode && !locked() && !overlaySource) return;  // Game mode without lock: no absolute moves (click to lock first)
  const [x, y] = canvasCoords(e);
  pendingMove = { t: "mm", x, y, cw: canvas.width, ch: canvas.height };
  if (!moveScheduled) {
    moveScheduled = true;
    requestAnimationFrame(() => {
      moveScheduled = false;
      if (pendingMove) { sendInput(pendingMove); pendingMove = null; }
    });
  }
});
// ---------- Game mode: fullscreen + Keyboard Lock + Pointer Lock ----------
const stage = document.getElementById("stage");
const hud = document.getElementById("hud");
const gmStateEl = document.getElementById("gmstate");
let gameMode = false, kbLocked = false, lockErr = "", lockMode = "", overlaySource = false, curSource = "x11";
if (toggleViewBtn) {
  toggleViewBtn.onclick = () => {
    if (curSource === "headless") {
      if (locked()) document.exitPointerLock();
      sendInput({ t: "view", mode: "x11" });
    } else {
      sendInput({ t: "view", mode: "headless" });
    }
  };
}
function locked() { return document.pointerLockElement === canvas; }
function updateGameState() {
  const fs = !!document.fullscreenElement;
  const st = `Game mode: ${gameMode ? "ON" : "off"} | fullscreen: ${fs ? "yes" : "no"} | mouse lock: ` +
    `${locked() ? "yes" + (lockMode ? " (" + lockMode + ")" : "") : "no"} | keyboard lock (Esc to game): ` +
    `${kbLocked ? "yes" : "no"}${lockErr ? " | error: " + lockErr : ""}`;
  gmStateEl.textContent = st + ". Leave Game mode: Shift+Esc (or hold Esc 2 s).";
  if (gameMode && !locked()) hud.textContent = "Click the picture to lock the mouse. Shift+Esc = leave Game mode." + (lockErr ? " (" + lockErr + ")" : "");
  else if (gameMode && fs && !kbLocked) hud.textContent = "Keyboard Lock not active: Esc will leave fullscreen.";
  else hud.textContent = "";
}
// Must run inside a user gesture (click). Pointer Lock first: requestFullscreen consumes the gesture.
function requestLock() {
  if (locked()) return;
  lockErr = "";
  let p;
  try { p = canvas.requestPointerLock({ unadjustedMovement: true }); lockMode = "raw"; }
  catch (e) { p = null; lockMode = ""; }
  const plain = () => {
    lockMode = "";
    try {
      const q = canvas.requestPointerLock();
      if (q && q.catch) q.catch((e) => { lockErr = "pointer lock: " + (e && e.name || e); updateGameState(); });
    } catch (e) { lockErr = "pointer lock: " + (e && e.name || e); updateGameState(); }
  };
  if (p && p.catch) p.catch((e) => {
    // unadjustedMovement not supported (NotSupportedError) or other failure: try plain lock.
    lockErr = "raw lock: " + (e && e.name || e);
    plain();
    updateGameState();
  });
  else if (!p && lockMode !== "raw") plain();
}
async function lockKeyboard() {
  kbLocked = false;
  if (!(navigator.keyboard && navigator.keyboard.lock)) { lockErr = lockErr || "Keyboard Lock API missing (use Chrome/Edge)"; return; }
  try { await navigator.keyboard.lock(); kbLocked = true; }  // all keys, incl. Escape
  catch (e) {
    try { await navigator.keyboard.lock(["Escape"]); kbLocked = true; }
    catch (e2) { lockErr = "keyboard lock: " + (e2 && e2.name || e2); }
  }
}
function enterGameMode() {
  gameMode = true;
  requestLock();                          // sync, inside the click gesture
  let fp = null;
  try { if (!document.fullscreenElement) fp = stage.requestFullscreen({ navigationUI: "hide" }); } catch (_) {}
  Promise.resolve(fp).catch((e) => { lockErr = "fullscreen: " + (e && e.name || e); })
    .then(lockKeyboard).then(updateGameState);
  canvas.focus();
  ensureAudio();
  updateGameState();
}
function exitGameMode() {
  gameMode = false;
  try { if (navigator.keyboard && navigator.keyboard.unlock) navigator.keyboard.unlock(); } catch (_) {}
  kbLocked = false;
  if (locked()) document.exitPointerLock();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  releaseAll();
  updateGameState();
}
document.addEventListener("pointerlockchange", () => {
  relX = 0; relY = 0;
  if (relTimer) { clearTimeout(relTimer); relTimer = null; }
  if (locked()) lockErr = "";
  updateGameState();
});
document.addEventListener("pointerlockerror", () => {
  lockErr = lockErr || "pointer lock refused (click again in 1-2 s)";
  updateGameState();
});
document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement) {
    // Browser left fullscreen (hold Esc, F11, etc.): leave Game mode cleanly.
    if (gameMode) exitGameMode();
  } else if (gameMode && !kbLocked) {
    lockKeyboard().then(updateGameState);
  }
  updateGameState();
});
const gameBtn = document.getElementById("game");
gameBtn.onclick = enterGameMode;
canvas.addEventListener("dblclick", () => { if (!gameMode) enterGameMode(); });

const BTN_MAP = [1, 2, 3, 8, 9];
const heldButtons = new Set();
canvas.addEventListener("mousedown", (e) => {
  if (document.activeElement !== canvas) canvas.focus();
  e.preventDefault();
  if (gameMode && !locked() && !overlaySource) {
    // Click-to-recapture: this click only locks the mouse, it is not sent to the game.
    requestLock();
    if (document.fullscreenElement && !kbLocked) lockKeyboard().then(updateGameState);
    return;
  }
  const b = BTN_MAP[e.button] || (e.button + 1);
  if (locked()) flushRel(true);
  heldButtons.add(b);
  if (document.pointerLockElement !== canvas) {
    const [x, y] = canvasCoords(e);
    sendInput({ t: "mm", x, y, cw: canvas.width, ch: canvas.height });
  }
  sendInput({ t: "mb", b, d: 1 });
});
window.addEventListener("mouseup", (e) => {
  const b = BTN_MAP[e.button] || (e.button + 1);
  if (heldButtons.delete(b)) {
    if (locked()) flushRel(true);
    sendInput({ t: "mb", b, d: 0 });
  }
});
window.addEventListener("auxclick", (e) => {
  if (gameMode || locked()) e.preventDefault();
});
canvas.addEventListener("contextmenu", (e) => e.preventDefault());
canvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  const [x, y] = canvasCoords(e);
  const b = e.deltaY < 0 ? 4 : 5;
  const n = Math.min(5, Math.max(1, Math.round(Math.abs(e.deltaY) / 100)));
  if (!locked() && (!gameMode || overlaySource)) sendInput({ t: "mm", x, y, cw: canvas.width, ch: canvas.height });
  sendInput({ t: "mw", b, n });
}, { passive: false });

const heldKeys = new Set();
function isBrowserShortcut(e) {
  if (gameMode) return e.code === "F12";
  if (e.code === "F5" || e.code === "F11" || e.code === "F12") return true;
  return e.ctrlKey && ["r", "l", "t", "w", "n", "d"].includes(e.key.toLowerCase());
}
// Capture phase so nothing else sees the key first. Note: preventDefault() alone can NOT stop the
// browser from leaving fullscreen / pointer lock on Esc; only Keyboard Lock (fullscreen) can.
window.addEventListener("keydown", (e) => {
  if (gameMode && e.code === "Escape" && e.shiftKey) {
    e.preventDefault(); e.stopPropagation();
    exitGameMode();
    return;
  }
  if (isBrowserShortcut(e)) return;
  const k = xkey(e.code, e.key);
  if (!k) return;
  e.preventDefault();
  e.stopPropagation();
  if (!e.repeat) { heldKeys.add(k); sendInput({ t: "kd", k }); }
}, { capture: true });
window.addEventListener("keyup", (e) => {
  const k = xkey(e.code, e.key);
  if (!k) return;
  e.preventDefault();
  e.stopPropagation();
  if (heldKeys.delete(k)) sendInput({ t: "ku", k });
}, { capture: true });
function releaseAll() {
  for (const k of heldKeys) sendInput({ t: "ku", k });
  heldKeys.clear();
  for (const b of heldButtons) sendInput({ t: "mb", b, d: 0 });
  heldButtons.clear();
  releaseGamepads();
}
window.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) releaseAll();
});

// ---------- controller: Web Gamepad API -> XInput SHM + dual-rumble ----------
const gpStateEl = document.getElementById("gpstate");
const GP_BTN_BITS = [
  [0, 0x1000],  // A
  [1, 0x2000],  // B
  [2, 0x4000],  // X
  [3, 0x8000],  // Y
  [4, 0x0100],  // LB
  [5, 0x0200],  // RB
  [8, 0x0020],  // Back
  [9, 0x0010],  // Start
  [10, 0x0040], // LS
  [11, 0x0080], // RS
  [12, 0x0001], // DUp
  [13, 0x0002], // DDown
  [14, 0x0004], // DLeft
  [15, 0x0008], // DRight
  [16, 0x0400], // Guide
];
const gpActive = new Map(); // slot -> { key, id, map, nb, na, tx, lastSent, infoSent }
let gpPollTimer = null;
let lastGpUiT = 0;

function clampU8(v) { return Math.max(0, Math.min(255, Math.round((v || 0) * 255))); }
function clampI16(v) { return Math.max(-32768, Math.min(32767, Math.round((v || 0) * 32767))); }
function updateGpLabel() {
  if (!gpActive.size) { gpStateEl.textContent = "Controller: none (press any button)"; return; }
  const names = [];
  for (const [slot, info] of gpActive) {
    const meta = `[map=${info.map} ${info.nb}b/${info.na}a]`;
    names.push(`#${slot + 1}: ${info.id.slice(0, 32)} ${meta} ${info.stat} tx=${info.tx}`);
  }
  gpStateEl.textContent = "Controller " + names.join(" | ");
}
function ensureGpTimer() {
  if (gpActive.size && !gpPollTimer) {
    gpPollTimer = setInterval(() => pollGamepads(false), 8); // 125 Hz
  } else if (!gpActive.size && gpPollTimer) {
    clearInterval(gpPollTimer);
    gpPollTimer = null;
  }
}
function pollGamepads(force) {
  const pads = navigator.getGamepads ? navigator.getGamepads() : [];
  const now = performance.now();
  const seen = new Set();
  let uiChanged = false;
  for (let i = 0; i < pads.length; i++) {
    const gp = pads[i];
    if (!gp || !gp.connected) continue;
    if (i >= 4) {
      if (force) console.warn("gamepad at index >= 4 ignored:", i, gp.id);
      continue;
    }
    seen.add(i);
    const prev = gpActive.get(i);
    if (prev) delete prev.missingSince;
    let buttons = 0;
    for (const [idx, bit] of GP_BTN_BITS) {
      const btn = gp.buttons[idx];
      if (btn && (btn.pressed || btn.value > 0.5)) buttons |= bit;
    }
    const lt = clampU8(gp.buttons[6] ? gp.buttons[6].value : 0);
    const rt = clampU8(gp.buttons[7] ? gp.buttons[7].value : 0);
    const dz = (v) => Math.abs(v || 0) < 0.08 ? 0 : v; // stick deadzone (DualSense jitter otherwise floods 125 Hz packets)
    const lx = clampI16(dz(gp.axes[0]));
    const ly = clampI16(-dz(gp.axes[1]));
    const rx = clampI16(dz(gp.axes[2]));
    const ry = clampI16(-dz(gp.axes[3]));
    const key = `${buttons},${lt},${rt},${lx},${ly},${rx},${ry}`;
    const mapStr = gp.mapping || "raw";
    const nb = gp.buttons ? gp.buttons.length : 0;
    const na = gp.axes ? gp.axes.length : 0;
    const stat = `b=0x${buttons.toString(16)} L=(${lx},${ly}) R=(${rx},${ry}) T=(${lt},${rt})`;
    const isNew = !prev;
    if (isNew || (force && (!prev.infoSent || ws && ws.readyState === 1))) {
      sendInput({ t: "gpinfo", i, id: gp.id || "Gamepad", map: mapStr, nb, na });
    }
    let tx = prev ? prev.tx : 0;
    let lastSent = prev ? prev.lastSent : 0;
    if (force || isNew || prev.key !== key || (now - prev.lastSent >= 1000)) {
      sendInput({ t: "gp", i, c: 1, b: buttons, lt, rt, lx, ly, rx, ry });
      tx++;
      lastSent = now;
    }
    gpActive.set(i, { key, id: gp.id || "Gamepad", map: mapStr, nb, na, stat, tx, lastSent, infoSent: true });
    if (isNew || prev.key !== key) uiChanged = true;
  }
  for (const slot of Array.from(gpActive.keys())) {
    if (!seen.has(slot)) {
      // Grace: only report disconnect after 1.5 s continuously missing,
      // so brief getGamepads() gaps don't flap the pad in Steam.
      const prev = gpActive.get(slot);
      if (!prev.missingSince) prev.missingSince = now;
      if (now - prev.missingSince < 1500) continue;
      gpActive.delete(slot);
      sendInput({ t: "gp", i: slot, c: 0 });
      uiChanged = true;
    }
  }
  if (uiChanged && (!gpActive.size || now - lastGpUiT >= 100 || force)) {
    lastGpUiT = now;
    updateGpLabel();
  }
  ensureGpTimer();
}
function releaseGamepads() {
  for (const [slot, prev] of gpActive) {
    if (prev.key !== "0,0,0,0,0,0,0") {
      sendInput({ t: "gp", i: slot, c: 1, b: 0, lt: 0, rt: 0, lx: 0, ly: 0, rx: 0, ry: 0 });
      prev.key = "0,0,0,0,0,0,0";
    }
  }
}
window.addEventListener("gamepadconnected", () => pollGamepads(true));
window.addEventListener("gamepaddisconnected", (e) => {
  // Mark missing only; pollGamepads() sends c:0 after the 1.5 s grace.
  if (e.gamepad && e.gamepad.index < 4) {
    const prev = gpActive.get(e.gamepad.index);
    if (prev && !prev.missingSince) prev.missingSince = performance.now();
  }
  pollGamepads(false);
});
window.addEventListener("pagehide", () => {
  // Zero inputs but keep connected on the server: its stale-expiry (6 s)
  // disconnects cleanly if we don't come back (e.g. reload), no flap.
  releaseGamepads();
  gpActive.clear();
});
setInterval(() => pollGamepads(false), 1000);

connect();
</script>
</body>
</html>
"""


def avcc_to_annexb(extradata: bytes) -> bytes:
    """Convert an AVCDecoderConfigurationRecord (starts with 0x01) to Annex-B SPS/PPS."""
    out = bytearray()
    num_sps = extradata[5] & 0x1F
    pos = 6
    for _ in range(num_sps):
        n = struct.unpack_from(">H", extradata, pos)[0]
        pos += 2
        out += b"\x00\x00\x00\x01" + extradata[pos:pos + n]
        pos += n
    num_pps = extradata[pos]
    pos += 1
    for _ in range(num_pps):
        n = struct.unpack_from(">H", extradata, pos)[0]
        pos += 2
        out += b"\x00\x00\x00\x01" + extradata[pos:pos + n]
        pos += n
    return bytes(out)


def make_test_frame(i: int) -> np.ndarray:
    """RGB test pattern: moving colour gradient, scrolling bar and bouncing box."""
    arr = np.empty((H, W, 3), dtype=np.uint8)
    x = np.arange(W, dtype=np.int32)
    arr[:, :, 0] = ((x + i * 8) % 256).astype(np.uint8)[None, :]
    arr[:, :, 1] = ((np.arange(H, dtype=np.int32)[:, None] + i * 4) % 256).astype(np.uint8)
    arr[:, :, 2] = (i * 3) % 256
    # scrolling vertical white bar
    bar_x = int((i * 12) % W)
    arr[:, bar_x:bar_x + 12, :] = 255
    # bouncing box (white square with red centre)
    bx = int((W - 120) * (0.5 + 0.5 * np.sin(i * 0.05)))
    by = int((H - 120) * (0.5 + 0.5 * np.cos(i * 0.07)))
    arr[by:by + 120, bx:bx + 120, :] = 255
    arr[by + 40:by + 80, bx + 40:bx + 80, 0] = 255
    arr[by + 40:by + 80, bx + 40:bx + 80, 1] = 0
    arr[by + 40:by + 80, bx + 40:bx + 80, 2] = 0
    return arr


def make_encoder():
    import av

    codec = av.codec.CodecContext.create("h264_nvenc", "w")
    codec.width, codec.height = W, H
    codec.pix_fmt = "yuv420p"
    codec.time_base = fractions.Fraction(1, FPS)
    codec.framerate = fractions.Fraction(FPS, 1)
    codec.bit_rate = BITRATE
    codec.gop_size = GOP
    codec.options = {
        "preset": "p1",
        "tune": "ll",
        "rc": "cbr",
        "zerolatency": "1",
        "delay": "0",
        "profile": "high",
        "g": str(GOP),
        "forced-idr": "1",
    }
    codec.open()
    extradata = bytes(codec.extradata or b"")
    if extradata[:1] == b"\x01":
        extradata = avcc_to_annexb(extradata)
    print(f"encoder open: extradata={len(extradata)} bytes, annexb={extradata[:4] == b'\\x00\\x00\\x00\\x01'}", flush=True)
    return codec, extradata


def split_annexb_access_units(buf: bytearray, out: list):
    """Split Annex-B data (with AUD NALs) into access units; mutates buf, appends complete AUs to out."""
    # Locate start codes: (start_of_startcode, nal_header_offset, nal_type)
    nals = []
    i = 0
    n = len(buf)
    while True:
        p = buf.find(b"\x00\x00\x01", i)
        if p < 0:
            break
        h = p + 3
        if h < n:
            s = p - 1 if p > 0 and buf[p - 1] == 0 else p
            nals.append((s, h, buf[h] & 0x1F))
        i = p + 3
    if not nals:
        return
    aud_starts = [s for (s, _h, t) in nals if t == 9]
    if not aud_starts:
        return
    # Emit each complete AU (from one AUD up to the next AUD).
    for a, b in zip(aud_starts, aud_starts[1:]):
        out.append(bytes(buf[a:b]))
    # Keep the current (unfinished) AU from the last AUD onward.
    del buf[:aud_starts[-1]]


def annexb_has_keyframe(data: bytes) -> bool:
    i = 0
    while True:
        p = data.find(b"\x00\x00\x01", i)
        if p < 0:
            return False
        off = p + 3
        if off < len(data) and (data[off] & 0x1F) in (5, 7):
            return True
        i = p + 3


KEYSYM_RE = re.compile(r"[A-Za-z0-9_]{1,32}")


class StreamCfg:
    """Per-client stream settings, set from the browser with {"t":"cfg",...}."""

    def __init__(self):
        self.bitrate = BITRATE
        self.fps = 0            # 0 = no cap (encode every new game frame)
        self.preset = "balanced"
        self.scale = 0          # 0 = native, 720 = 1280x720, 1080 = 1920x1080
        self.ver = 0

    def update(self, m) -> bool:
        old = (self.bitrate, self.fps, self.preset, self.scale)
        try:
            if "bitrate" in m:
                self.bitrate = max(1_000_000, min(80_000_000, int(m["bitrate"])))
            if "fps" in m:
                self.fps = max(0, min(240, int(m["fps"])))
            if m.get("preset") in NV_PRESETS:
                self.preset = m["preset"]
            if "scale" in m and int(m["scale"]) in (0, 720, 1080):
                self.scale = int(m["scale"])
        except (TypeError, ValueError):
            pass
        changed = old != (self.bitrate, self.fps, self.preset, self.scale)
        if changed:
            self.ver += 1
        return changed

    def __repr__(self):
        return (f"bitrate={self.bitrate / 1e6:.0f}Mbps fps={self.fps or 'max'} "
                f"preset={self.preset} scale={self.scale or 'native'}")


class Session:
    """State shared by the WebSocket tasks and the encoder thread of one client."""

    def __init__(self):
        self.cfg = StreamCfg()
        self.force_idr = threading.Event()
        self.stop = threading.Event()
        self.ws_lock = asyncio.Lock()
        self.input_w = W
        self.input_h = H
        self.input_window = None
        self.focus_win_dirty = False
        self.xdo = None
        self.ack_ts = 0          # server timestamp (us) of the newest frame the client decoded
        self.ack_rx = 0.0        # monotonic time the last ack arrived
        self.cur_source = "x11"
        self.force_x11 = False
        self.want_source = None

    async def send_bytes(self, ws, data: bytes):
        async with self.ws_lock:
            await ws.send_bytes(data)

    async def send_json(self, ws, obj: dict):
        async with self.ws_lock:
            await ws.send_text(json.dumps(obj))

    def handle_control(self, m) -> bool:
        """Handle non-input messages. Returns True if the message was a control message."""
        t = m.get("t")
        if t == "ack":
            try:
                self.ack_ts = max(self.ack_ts, int(m.get("ts", 0)))
                self.ack_rx = time.monotonic()
            except (TypeError, ValueError):
                pass
            return True
        if t == "cfg":
            if self.cfg.update(m):
                print(f"stream cfg: {self.cfg}", flush=True)
            return True
        if t == "key" or m.get("type") == "keyframe":
            self.force_idr.set()
            return True
        if t == "view":
            mode = str(m.get("mode", "")).lower()
            if mode == "x11":
                self.force_x11 = True
                self.want_source = "x11"
            elif mode in ("headless", "game", "auto"):
                self.force_x11 = False
                self.want_source = "headless"
            return True
        return False


class GamepadShm:
    """Seqlock-protected shared memory XInput bridge (/dev/shm/gamepad_state.bin)."""

    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o666)
        try:
            os.chmod(path, 0o666)
        except OSError:
            pass
        try:
            if os.fstat(self.fd).st_size != GAMEPAD_SHM_SIZE:
                os.ftruncate(self.fd, GAMEPAD_SHM_SIZE)
        except OSError:
            os.ftruncate(self.fd, GAMEPAD_SHM_SIZE)
        self.mm = mmap.mmap(self.fd, GAMEPAD_SHM_SIZE, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        self._seq = [0] * GAMEPAD_SLOTS
        self._pkt = [0] * GAMEPAD_SLOTS
        self._last_rumble = [0] * GAMEPAD_SLOTS
        self._seen = [0.0] * GAMEPAD_SLOTS
        self._conn = [False] * GAMEPAD_SLOTS
        self._overlay_active = False
        # Preserve a valid SHM file across stream_server restarts. Zeroing it
        # makes the game's XInput DLL see a disconnect and can leave DRG with
        # a dead/stale pad until the game is restarted.
        valid = False
        try:
            hmagic, hver, _, hres = struct.unpack_from("<4I", self.mm, 0)
            if hmagic == GAMEPAD_MAGIC and hver == 1:
                valid = True
                self._overlay_active = bool(hres & SHM_FLAG_OVERLAY_ACTIVE)
                now = time.monotonic()
                for i in range(GAMEPAD_SLOTS):
                    base = 64 + i * 64
                    conn, pkt = struct.unpack_from("<II", self.mm, base)
                    seq = struct.unpack_from("<I", self.mm, base + 28)[0]
                    if seq & 1:
                        seq += 1
                        struct.pack_into("<I", self.mm, base + 28, seq)
                    self._pkt[i] = pkt
                    self._seq[i] = seq
                    self._conn[i] = bool(conn)
                    self._seen[i] = now if conn else 0.0
        except Exception:
            valid = False
        if not valid:
            self.mm[:GAMEPAD_SHM_SIZE] = b"\x00" * GAMEPAD_SHM_SIZE
            struct.pack_into("<4I", self.mm, 0, GAMEPAD_MAGIC, 1, GAMEPAD_SLOTS, 0)

    def update(self, slot: int, connected: bool, buttons: int = 0, lt: int = 0, rt: int = 0,
               lx: int = 0, ly: int = 0, rx: int = 0, ry: int = 0):
        if not (0 <= slot < GAMEPAD_SLOTS):
            return
        self._seen[slot] = time.monotonic()
        self._conn[slot] = bool(connected)
        base = 64 + slot * 64
        seq_odd = (self._seq[slot] + 1) & 0xFFFFFFFF
        if not (seq_odd & 1):
            seq_odd = (seq_odd + 1) & 0xFFFFFFFF
        seq_even = (seq_odd + 1) & 0xFFFFFFFF
        self._seq[slot] = seq_even
        if connected:
            self._pkt[slot] = (self._pkt[slot] + 1) & 0xFFFFFFFF
        conn_i = 1 if connected else 0
        b_u16 = buttons & 0xFFFF
        lt_u8 = max(0, min(255, lt))
        rt_u8 = max(0, min(255, rt))
        lx_i16 = max(-32768, min(32767, lx))
        ly_i16 = max(-32768, min(32767, ly))
        rx_i16 = max(-32768, min(32767, rx))
        ry_i16 = max(-32768, min(32767, ry))
        state_b = struct.pack(
            "<2IH2B4h",
            conn_i, self._pkt[slot], b_u16, lt_u8, rt_u8, lx_i16, ly_i16, rx_i16, ry_i16,
        )
        ts_b = struct.pack("<Q", int(time.time() * 1000))
        seq_odd_b = struct.pack("<I", seq_odd)
        seq_even_b = struct.pack("<I", seq_even)
        self.mm[base + 28:base + 32] = seq_odd_b
        self.mm[base:base + 20] = state_b
        self.mm[base + 32:base + 40] = ts_b
        self.mm[base + 28:base + 32] = seq_even_b

    def clear_all(self):
        for i in range(GAMEPAD_SLOTS):
            self.update(i, False)

    def set_overlay_active(self, active: bool):
        want = bool(active)
        if self._overlay_active == want:
            return
        self._overlay_active = want
        self.mm[12:16] = struct.pack("<I", SHM_FLAG_OVERLAY_ACTIVE if want else 0)

    def zero_connected(self):
        # WS went away: neutral inputs, stay connected so Steam doesn't flap.
        for i in range(GAMEPAD_SLOTS):
            if self._conn[i]:
                self.update(i, True)

    def expire_stale(self, timeout=6.0):
        # No gp update for `timeout` s (browser gone / pad vanished): disconnect.
        now = time.monotonic()
        for i in range(GAMEPAD_SLOTS):
            if self._conn[i] and now - self._seen[i] > timeout:
                self.update(i, False)

    def poll_rumble(self):
        events = []
        for i in range(GAMEPAD_SLOTS):
            base = 64 + i * 64
            conn = struct.unpack_from("<I", self.mm, base)[0]
            rseq, rl, rr = struct.unpack_from("<I2H", self.mm, base + 20)
            if rseq != self._last_rumble[i]:
                self._last_rumble[i] = rseq
                if conn:
                    events.append((i, rl, rr))
        return events


GAMEPAD_SHM = GamepadShm(GAMEPAD_FILE)


async def spawn_xtest_helper():
    return await asyncio.create_subprocess_exec(
        sys.executable, "-u", os.path.abspath(__file__), "--xtest-helper",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        env={**os.environ, "DISPLAY": DISPLAY},
    )


async def input_loop(ws, sess: Session):
    input_count = 0
    gp_active_count = 0
    gp_last_log_t = 0.0
    gp_prev_conn = {}
    gp_prev_b = {}
    last_guide_t = 0.0

    async def write_cmds(lines):
        for attempt in range(2):
            if sess.xdo is None or sess.xdo.returncode is not None:
                sess.xdo = await spawn_xtest_helper()
            try:
                sess.xdo.stdin.write(("\n".join(lines) + "\n").encode())
                await sess.xdo.stdin.drain()
                return True
            except (BrokenPipeError, ConnectionResetError, OSError):
                sess.xdo = None
                if attempt == 1:
                    return False
        return False

    try:
        while not sess.stop.is_set():
            text = await ws.receive_text()
            try:
                m = json.loads(text)
            except Exception:
                continue
            if sess.handle_control(m):
                continue
            t = m.get("t")
            w, h, window = sess.input_w, sess.input_h, sess.input_window
            cmds = []
            if sess.focus_win_dirty and window:
                cmds.append(f"f {window}")
                sess.focus_win_dirty = False
            try:
                if t == "mm":
                    cw = max(1, int(m.get("cw", w)))
                    ch = max(1, int(m.get("ch", h)))
                    sx = max(0, min(w - 1, int(int(m["x"]) * w / cw)))
                    sy = max(0, min(h - 1, int(int(m["y"]) * h / ch)))
                    cmds.append(f"m {sx} {sy}")
                elif t == "mr":
                    dx = int(m.get("dx", 0))
                    dy = int(m.get("dy", 0))
                    if dx or dy:
                        cmds.append(f"r {dx} {dy}")
                elif t == "mb":
                    btn = int(m["b"])
                    if 1 <= btn <= 9:
                        cmds.append(f"b {1 if m.get('d') else 0} {btn}")
                elif t == "mw":
                    btn = int(m["b"])
                    n = max(1, min(5, int(m.get("n", 1))))
                    if 4 <= btn <= 7:
                        cmds.append(f"w {btn} {n}")
                elif t in ("kd", "ku"):
                    k = str(m.get("k", ""))
                    # Only plain keysym names (e.g. Escape, w, Shift_L, KP_1); blocks command injection.
                    if KEYSYM_RE.fullmatch(k):
                        cmds.append(f"k {1 if t == 'kd' else 0} {k}")
                elif t == "rel":
                    cmds.append("x")
                elif t == "gpinfo":
                    slot = int(m.get("i", 0))
                    print(
                        f"gp info slot={slot}: id={str(m.get('id', ''))[:80]!r} "
                        f"map={str(m.get('map', ''))!r} nb={int(m.get('nb', 0))} na={int(m.get('na', 0))}",
                        flush=True,
                    )
                    continue
                elif t == "gp":
                    slot = int(m.get("i", 0))
                    conn = bool(m.get("c", 1))
                    if gp_prev_conn.get(slot) != conn:
                        gp_prev_conn[slot] = conn
                        print(f"gp slot={slot} conn={int(conn)}", flush=True)
                    if conn:
                        b = int(m.get("b", 0))
                        lt = int(m.get("lt", 0))
                        rt = int(m.get("rt", 0))
                        lx = int(m.get("lx", 0))
                        ly = int(m.get("ly", 0))
                        rx = int(m.get("rx", 0))
                        ry = int(m.get("ry", 0))
                        prev_b = gp_prev_b.get(slot, 0)
                        gp_prev_b[slot] = b
                        if (b & 0x0400) and not (prev_b & 0x0400):
                            now_g = time.monotonic()
                            if sess.cur_source == "headless" and (now_g - last_guide_t) >= 1.0:
                                last_guide_t = now_g
                                print("gp Guide pressed in-game -> opening Steam Big Picture", flush=True)
                                GAMEPAD_SHM.set_overlay_active(True)
                                open_steam_bigpicture()
                        GAMEPAD_SHM.update(slot, True, b, lt, rt, lx, ly, rx, ry)
                        if b or lt or rt or lx or ly or rx or ry:
                            gp_active_count += 1
                            now_gp = time.monotonic()
                            if gp_active_count <= 5 or (now_gp - gp_last_log_t) >= 2.0:
                                gp_last_log_t = now_gp
                                print(
                                    f"gp #{gp_active_count} slot={slot} b=0x{b:04x} "
                                    f"lt={lt} rt={rt} L=({lx},{ly}) R=({rx},{ry})",
                                    flush=True,
                                )
                    else:
                        gp_prev_b[slot] = 0
                        GAMEPAD_SHM.update(slot, False)
                    continue
            except (KeyError, TypeError, ValueError):
                continue
            if cmds:
                if await write_cmds(cmds):
                    input_count += 1
                    if input_count <= 5 or input_count % 200 == 0:
                        print(f"input #{input_count}: {cmds}", flush=True)
    except Exception:
        pass
    finally:
        sess.stop.set()
        GAMEPAD_SHM.zero_connected()
        try:
            if sess.xdo and sess.xdo.stdin and not sess.xdo.stdin.is_closing():
                sess.xdo.stdin.write(b"x\n")
                sess.xdo.stdin.close()
        except Exception:
            pass


async def rumble_loop(ws, sess: Session):
    try:
        while not sess.stop.is_set():
            for slot, left, right in GAMEPAD_SHM.poll_rumble():
                await sess.send_json(ws, {"t": "rumble", "i": slot, "l": left, "r": right})
            await asyncio.sleep(0.025)
    except Exception:
        pass


async def audio_loop(ws, sess: Session):
    if not AUDIO_ENABLED:
        return
    try:
        ap = await asyncio.create_subprocess_exec(
            "parec", "--raw", "--format=s16le", f"--rate={AUDIO_RATE}", f"--channels={AUDIO_CH}",
            f"--device={AUDIO_DEVICE}", "--latency-msec=20",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env={**os.environ, "PULSE_SERVER": AUDIO_SOCKET},
        )
    except Exception as e:
        print(f"audio capture not started: {e}", flush=True)
        return
    sent_a = 0
    try:
        while not sess.stop.is_set():
            data = await ap.stdout.readexactly(AUDIO_CHUNK)
            ts_us = time.time_ns() // 1000
            await sess.send_bytes(ws, struct.pack("<BQ", FLAG_AUDIO, ts_us) + data)
            sent_a += 1
            if sent_a == 1 or sent_a % 1000 == 0:
                print(f"audio chunks sent: {sent_a}", flush=True)
    except Exception as e:
        if not sess.stop.is_set():
            print(f"audio capture ended after {sent_a} chunks: {type(e).__name__}: {e}", flush=True)
    finally:
        if ap.returncode is None:
            ap.kill()
            await ap.wait()


def get_display_size() -> tuple[int, int]:
    """Read current Xvfb display dimensions via xdpyinfo."""
    try:
        out = subprocess.run(
            ["xdpyinfo"], capture_output=True, text=True,
            env={**os.environ, "DISPLAY": DISPLAY}, timeout=2,
        ).stdout
        m = re.search(r"dimensions:\s+(\d+)x(\d+)\s+pixels", out)
        if m:
            return int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    return W, H


def scaled_dims(sw: int, sh: int, scale: int) -> tuple[int, int]:
    if scale == 720:
        return 1280, 720
    if scale == 1080:
        return 1920, 1080
    return sw, sh


def read_ring_pub(path: str):
    """Non-blocking snapshot of (ino, size, pub) from ring header, or None."""
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            st = os.fstat(fd)
            if st.st_size < RING_HDR:
                return None
            hdr = os.pread(fd, 64, 0)
            if len(hdr) < 64:
                return None
            magic = struct.unpack_from("<I", hdr, 0)[0]
            if magic != HEADLESS_MAGIC:
                return None
            pub = struct.unpack_from("<Q", hdr, 40)[0]
            return st.st_ino, st.st_size, pub, st.st_mtime
        finally:
            os.close(fd)
    except OSError:
        return None


async def is_ring_active(path: str) -> bool:
    s1 = read_ring_pub(path)
    if s1 is None:
        return False
    await asyncio.sleep(0.12)
    s2 = read_ring_pub(path)
    if s2 is None:
        return False
    if s2[2] != s1[2] and s2[2] != 0:
        return True
    return s2[2] != 0 and (time.time() - s2[3]) < 1.5


def active_window_info() -> tuple[str, str, int, int]:
    """Return (title, class, width, height) of the active X window."""
    env = {**os.environ, "DISPLAY": DISPLAY}
    try:
        wid = subprocess.run(
            ["xdotool", "getactivewindow"],
            capture_output=True, text=True, env=env, timeout=1,
        ).stdout.strip()
        if not wid:
            return "", "", 0, 0
        title = subprocess.run(
            ["xdotool", "getwindowname", wid],
            capture_output=True, text=True, env=env, timeout=1,
        ).stdout.strip()
        prop = subprocess.run(
            ["xprop", "-id", wid, "WM_CLASS"],
            capture_output=True, text=True, env=env, timeout=1,
        ).stdout.strip()
        m = re.search(r'=\s*"([^"]*)"', prop)
        cls = m.group(1) if m else ""
        geo = subprocess.run(
            ["xdotool", "getwindowgeometry", "--shell", wid],
            capture_output=True, text=True, env=env, timeout=1,
        ).stdout
        gw = gh = 0
        for line in geo.splitlines():
            if line.startswith("WIDTH="):
                gw = int(line.split("=", 1)[1])
            elif line.startswith("HEIGHT="):
                gh = int(line.split("=", 1)[1])
        return title, cls, gw, gh
    except Exception:
        return "", "", 0, 0


def steam_overlay_active() -> bool:
    """True when Steam Big Picture / fullscreen overlay is the active X window."""
    title, cls, gw, gh = active_window_info()
    low_title = title.lower()
    low_cls = cls.lower()
    if "steam big picture" in low_title or "steam overlay" in low_title:
        return True
    if low_cls in ("steamwebhelper", "steam", "steamwebhelper64") and "steam_app_" not in low_cls:
        dw, dh = get_display_size()
        # Steam desktop client window is 1920x1050 (tint2 bar); BPM/overlay covers the full display.
        return gw >= dw and gh >= dh
    return False


def game_window_focused() -> bool:
    """True when the Deep Rock Galactic window is the active X window."""
    title, cls, _, _ = active_window_info()
    return "deep rock galactic" in title.lower() or "steam_app_548430" in cls.lower()


def focus_game_window() -> bool:
    """Raise and activate the DRG window (e.g. after BPM Resume leaves Steam on top)."""
    env = {**os.environ, "DISPLAY": DISPLAY}
    try:
        wids = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--name", "Deep Rock Galactic"],
            capture_output=True, text=True, env=env, timeout=2,
        ).stdout.split()
        if not wids:
            return False
        wid = wids[-1]
        subprocess.run(["xdotool", "windowraise", wid],
                       capture_output=True, env=env, timeout=2)
        subprocess.run(["xdotool", "windowactivate", wid],
                       capture_output=True, env=env, timeout=2)
        return True
    except Exception:
        return False


def focus_steam_window() -> bool:
    """Raise and activate Steam's window so it sits above any game X window."""
    env = {**os.environ, "DISPLAY": DISPLAY}
    try:
        candidates = []
        root_out = subprocess.run(
            ["xprop", "-root", "_NET_CLIENT_LIST"],
            capture_output=True, text=True, env=env, timeout=2,
        ).stdout
        for hex_id in re.findall(r"0x[0-9a-fA-F]+", root_out):
            candidates.append(str(int(hex_id, 16)))
        if not candidates:
            candidates = subprocess.run(
                ["xdotool", "search", "--onlyvisible", "--class", "steam"],
                capture_output=True, text=True, env=env, timeout=2,
            ).stdout.split()
        best_wid = None
        for wid in candidates:
            prop = subprocess.run(
                ["xprop", "-id", wid, "WM_CLASS", "_NET_WM_NAME"],
                capture_output=True, text=True, env=env, timeout=1,
            ).stdout
            low_p = prop.lower()
            if "steam_app_" in low_p or '"tint2"' in low_p:
                continue
            if '"steam"' not in low_p and '"steamwebhelper"' not in low_p:
                continue
            geo = subprocess.run(
                ["xdotool", "getwindowgeometry", "--shell", wid],
                capture_output=True, text=True, env=env, timeout=1,
            ).stdout
            gw = gh = 0
            for line in geo.splitlines():
                if line.startswith("WIDTH="):
                    gw = int(line.split("=", 1)[1])
                elif line.startswith("HEIGHT="):
                    gh = int(line.split("=", 1)[1])
            if gw >= 600 and gh >= 400:
                best_wid = wid
        if not best_wid:
            return False
        subprocess.run(["xdotool", "windowraise", best_wid],
                       capture_output=True, env=env, timeout=2)
        subprocess.run(["xdotool", "windowactivate", "--sync", best_wid],
                       capture_output=True, env=env, timeout=2)
        return True
    except Exception:
        return False


def _steam_uri(uri: str) -> None:
    env = {
        **os.environ,
        "HOME": "/home/steam",
        "DISPLAY": DISPLAY,
        "XDG_RUNTIME_DIR": "/tmp/runtime-steam",
    }
    env.pop("STEAM_RUNTIME", None)
    try:
        subprocess.Popen(
            ["runuser", "-u", "steam", "--",
             "/home/steam/.local/share/Steam/steamrt64/steam", uri],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        print(f"steam uri {uri} failed: {e}", flush=True)


def open_steam_bigpicture() -> None:
    _steam_uri("steam://open/bigpicture")


def close_steam_bigpicture() -> None:
    _steam_uri("steam://close/bigpicture")


def center_pointer() -> None:
    """Put the X pointer back in the middle so relative mouse look has room both ways."""
    env = {**os.environ, "DISPLAY": DISPLAY}
    try:
        dw, dh = get_display_size()
        subprocess.run(["xdotool", "mousemove", str(dw // 2), str(dh // 2)],
                       capture_output=True, env=env, timeout=1)
    except Exception:
        pass


async def relay_h264(ws, sess: Session, proc, label: str):
    buf = bytearray()
    aus = []
    sent = 0
    t0 = time.monotonic()
    try:
        while True:
            chunk = await proc.stdout.read(65536)
            if not chunk:
                break
            buf += chunk
            split_annexb_access_units(buf, aus)
            while aus:
                au = aus.pop(0)
                is_key = annexb_has_keyframe(au)
                ts_us = time.time_ns() // 1000
                header = struct.pack("<BQ", 1 if is_key else 0, ts_us)
                await sess.send_bytes(ws, header + au)
                sent += 1
                if sent % 300 == 0:
                    dt = time.monotonic() - t0
                    print(f"{label}: sent {sent} AUs in {dt:.1f}s ({sent / dt:.1f} fps)", flush=True)
    except Exception as e:
        if not sess.stop.is_set():
            print(f"{label} stream ended after {sent} AUs: {type(e).__name__}: {e}", flush=True)
    return sent


async def stream_x11(ws, sess: Session):
    """Capture DISPLAY with ffmpeg x11grab, encode with NVENC, relay H.264 access units."""
    dw, dh = get_display_size()
    out_w, out_h = scaled_dims(dw, dh, sess.cfg.scale)
    x11_fps = min(60, sess.cfg.fps or 60)
    br = sess.cfg.bitrate
    preset = NV_PRESETS[sess.cfg.preset]
    aq = "1" if NV_SPATIAL_AQ.get(sess.cfg.preset, False) else "0"
    start_ver = sess.cfg.ver

    sess.input_w = dw
    sess.input_h = dh
    sess.input_window = None
    sess.force_idr.clear()

    vf = f"scale={out_w}:{out_h},format=yuv420p" if (out_w, out_h) != (dw, dh) else "format=yuv420p"
    cmd = [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-f", "x11grab", "-draw_mouse", "1", "-framerate", str(x11_fps),
        "-video_size", f"{dw}x{dh}", "-i", f"{DISPLAY}.0",
        "-vf", vf,
        "-c:v", "h264_nvenc", "-preset", preset, "-tune", "ull",
        "-rc", "cbr", "-zerolatency", "1", "-delay", "0",
        "-b:v", str(br), "-maxrate", str(br), "-bufsize", str(max(br // 10, 250_000)),
        "-g", "600", "-spatial-aq", aq, "-aq-strength", "8",
        "-profile:v", "high", "-aud", "1",
        "-flush_packets", "1", "-f", "h264", "pipe:1",
    ]
    print(f"starting x11 ({dw}x{dh} -> {out_w}x{out_h}, {sess.cfg}):", " ".join(cmd), flush=True)
    await sess.send_json(ws, {
        "t": "info", "source": "x11", "w": out_w, "h": out_h,
        "game_w": 0, "game_h": 0, "display_w": dw, "display_h": dh,
        "bitrate": br, "preset": sess.cfg.preset, "fps": sess.cfg.fps, "scale": sess.cfg.scale,
    })

    proc = await asyncio.create_subprocess_exec(
        *cmd, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    stderr_task = asyncio.create_task(proc.stderr.read())
    next_source = None

    async def watcher():
        nonlocal next_source
        last_snap = read_ring_pub(HEADLESS_FILE)
        overlay_on = None
        idle_since = None
        while not sess.stop.is_set() and proc.returncode is None:
            await asyncio.sleep(0.25)
            if sess.stop.is_set():
                break
            if sess.want_source == "x11":
                sess.want_source = None
            snap = read_ring_pub(HEADLESS_FILE)
            ring_advancing = (
                snap is not None and snap[2] != 0
                and last_snap is not None and snap[2] != last_snap[2]
            )
            if ring_advancing:
                idle_since = None
            else:
                if idle_since is None:
                    idle_since = time.monotonic()
                if sess.force_x11 and (time.monotonic() - idle_since) > 4.0:
                    sess.force_x11 = False
            if sess.want_source == "headless":
                sess.want_source = None
                sess.force_x11 = False
                if await asyncio.to_thread(steam_overlay_active):
                    close_steam_bigpicture()
                    await asyncio.sleep(0.6)
                if await is_ring_active(HEADLESS_FILE):
                    await asyncio.to_thread(focus_game_window)
                    await asyncio.to_thread(center_pointer)
                    next_source = "headless"
                    break
            elif SOURCE == "auto":
                overlay = await asyncio.to_thread(steam_overlay_active)
                if overlay != overlay_on:
                    overlay_on = overlay
                    print(f"x11: steam overlay active={overlay}", flush=True)
                if not overlay and not sess.force_x11:
                    if snap is not None and snap[2] != 0:
                        if not await asyncio.to_thread(game_window_focused):
                            # BPM closed via Resume: Steam client may stay on top; bring the game
                            # back to the front so input and the headless switch go to DRG.
                            if await asyncio.to_thread(focus_game_window):
                                print("x11: focused game window after overlay closed", flush=True)
                        if ring_advancing:
                            await asyncio.to_thread(center_pointer)
                            next_source = "headless"
                            break
            if snap is not None:
                last_snap = snap
            if sess.cfg.ver != start_ver or sess.force_idr.is_set() or get_display_size() != (dw, dh):
                sess.force_idr.clear()
                next_source = "x11"
                break
        if proc.returncode is None:
            proc.terminate()

    watch_task = asyncio.create_task(watcher())
    try:
        await relay_h264(ws, sess, proc, "x11")
    finally:
        watch_task.cancel()
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        err = b""
        try:
            err = await asyncio.wait_for(stderr_task, timeout=2)
        except Exception:
            stderr_task.cancel()
        if err:
            print("ffmpeg stderr:", err.decode("utf-8", "replace")[-1000:], flush=True)
    if not sess.stop.is_set() and next_source is None:
        await asyncio.sleep(0.5)
        return "x11"
    return None if sess.stop.is_set() else next_source


def find_game_window(w, h):
    """Find the visible X window matching Deep Rock Galactic or the headless frame size."""
    env = {**os.environ, "DISPLAY": DISPLAY}
    try:
        named = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--name", "Deep Rock Galactic"],
            capture_output=True, text=True, env=env, timeout=2,
        ).stdout.split()
        if named:
            return named[-1]
        out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", ""],
                             capture_output=True, text=True, env=env, timeout=2).stdout
    except Exception:
        return None
    for wid in out.split():
        try:
            info = subprocess.run(["xwininfo", "-id", wid],
                                  capture_output=True, text=True, env=env, timeout=2).stdout
        except Exception:
            continue
        if '"tint2"' in info or '"Openbox"' in info or '"Steam"' in info:
            continue
        gw = gh = None
        for line in info.splitlines():
            line = line.strip()
            if line.startswith("Width:"):
                gw = int(line.split()[1])
            elif line.startswith("Height:"):
                gh = int(line.split()[1])
        if gw == w and gh == h:
            return wid
    return None


_LIBC = ctypes.CDLL("libc.so.6", use_errno=True)
_LIBC.pread.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_longlong]
_LIBC.pread.restype = ctypes.c_ssize_t


def _pread_into(fd: int, ptr: int, nbytes: int, offset: int) -> bool:
    """Read nbytes at offset straight into a pre-allocated buffer; safe against O_TRUNC (no SIGBUS)."""
    got = 0
    while got < nbytes:
        r = _LIBC.pread(fd, ptr + got, nbytes - got, offset + got)
        if r > 0:
            got += r
        elif r < 0 and ctypes.get_errno() == errno.EINTR:
            continue
        else:
            return False
    return True


class RingReader:
    """SIGBUS-safe pread reader for the DXVK headless ring v3 file (RGBA8 or NV12, 3-slot seqlock)."""

    def __init__(self, path):
        self.path = path
        self.fd = None
        self.w = 0
        self.h = 0
        self.fmt = 0
        self.frame_bytes = 0
        self.slot_count = 0
        self.slot_size = 0
        self.data_offset = 0
        self.map_size = 0
        self.ino = None
        self.buf = None
        self.last_pub = 0
        self._last_stat = 0.0

    def try_open(self) -> bool:
        old_buf = self.buf if self.w and self.h else None
        old_key = (self.w, self.h, self.fmt)
        self.close()
        fd = None
        try:
            fd = os.open(self.path, os.O_RDONLY)
            st = os.fstat(fd)
            if st.st_size >= RING_HDR:
                hdr = os.pread(fd, 64, 0)
                if len(hdr) >= 64:
                    (magic, _ver, slots, w, h, fmt, _stride, slot_size,
                     data_offset, _r0, _pub) = struct.unpack_from("<10IQ", hdr, 0)
                    fbytes = (w * h * 3 // 2) if fmt == 1 else (w * h * 4)
                    need = data_offset + slots * slot_size
                    if (magic == HEADLESS_MAGIC and 0 < w <= 7680 and 0 < h <= 4320
                            and fmt in (0, 1) and (fmt == 0 or (w % 2 == 0 and h % 2 == 0))
                            and 1 <= slots <= 8
                            and slot_size >= SLOT_HDR + fbytes
                            and data_offset >= 64
                            and st.st_size >= need):
                        self.fd = fd
                        self.w, self.h, self.fmt = w, h, fmt
                        self.frame_bytes = fbytes
                        self.slot_count = slots
                        self.slot_size = slot_size
                        self.data_offset = data_offset
                        self.map_size = need
                        self.ino = st.st_ino
                        if old_buf is not None and old_key == (w, h, fmt):
                            self.buf = old_buf
                        elif fmt == 1:
                            self.buf = np.empty(fbytes, dtype=np.uint8)
                        else:
                            self.buf = np.empty((h, w, 4), dtype=np.uint8)
                        self.last_pub = 0
                        self._last_stat = time.monotonic()
                        return True
        except OSError:
            pass
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        return False

    def close(self):
        self.buf = None
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None

    def _read_slot_meta(self):
        if self.fd is None and not self.try_open():
            return None
        fd = self.fd
        now = time.monotonic()
        if now - self._last_stat >= 0.25:
            self._last_stat = now
            st = os.stat(self.path)
            if st.st_ino != self.ino or st.st_size < self.map_size or st.st_size > self.map_size + 65536:
                self.try_open()
                return None
        hdr = os.pread(fd, 48, 0)
        if len(hdr) < 48:
            self.close()
            return None
        magic = struct.unpack_from("<I", hdr, 0)[0]
        rw, rh, rfmt = struct.unpack_from("<3I", hdr, 12)
        if magic != HEADLESS_MAGIC or rw != self.w or rh != self.h or rfmt != self.fmt:
            self.try_open()
            return None
        pub = struct.unpack_from("<Q", hdr, 40)[0]
        if pub == 0 or pub == self.last_pub:
            return None
        slot = pub & 3
        serial = pub >> 2
        if serial == 0 or slot >= self.slot_count:
            return None
        base = self.data_offset + slot * self.slot_size
        off = base + SLOT_HDR
        if off + self.frame_bytes > self.map_size:
            return None
        sh_bytes = os.pread(fd, 24, base)
        if len(sh_bytes) < 24:
            self.close()
            return None
        smagic, state, sw, sh, sfmt, _stride = struct.unpack_from("<6I", sh_bytes, 0)
        if smagic != HEADLESS_MAGIC or state != (serial << 1) or sw != self.w or sh != self.h or sfmt != self.fmt:
            return None
        return fd, pub, base, state, off, serial

    def _verify_seqlock(self, fd: int, pub: int, base: int, state: int) -> bool:
        pub2 = os.pread(fd, 8, 40)
        st2 = os.pread(fd, 4, base + 4)
        if len(pub2) < 8 or len(st2) < 4:
            self.close()
            return False
        return struct.unpack("<Q", pub2)[0] == pub and struct.unpack("<I", st2)[0] == state

    def read_new(self):
        """Return (serial, w, h, np_buf) if a new frame was published since last read, else None."""
        try:
            meta = self._read_slot_meta()
            if meta is None:
                return None
            fd, pub, base, state, off, serial = meta
            if not _pread_into(fd, self.buf.ctypes.data, self.frame_bytes, off):
                self.close()
                return None
            if not self._verify_seqlock(fd, pub, base, state):
                return None
            self.last_pub = pub
            return serial, self.w, self.h, self.buf
        except OSError:
            self.close()
            return None

    def read_into_frame(self, get_frame):
        """Read newest ring frame straight into a reusable av.VideoFrame (zero numpy copy)."""
        import av
        try:
            meta = self._read_slot_meta()
            if meta is None:
                return None
            fd, pub, base, state, off, serial = meta
            vf = get_frame(self.w, self.h, self.fmt)
            if self.fmt == 1:
                y_bytes = self.w * self.h
                uv_bytes = y_bytes // 2
                p0, p1 = vf.planes[0], vf.planes[1]
                if p0.line_size == self.w and p1.line_size == self.w and p0.buffer_size >= y_bytes and p1.buffer_size >= uv_bytes:
                    if not (_pread_into(fd, p0.buffer_ptr, y_bytes, off) and _pread_into(fd, p1.buffer_ptr, uv_bytes, off + y_bytes)):
                        self.close()
                        return None
                else:
                    if not _pread_into(fd, self.buf.ctypes.data, self.frame_bytes, off):
                        self.close()
                        return None
                    p0.update(self.buf[:y_bytes])
                    p1.update(self.buf[y_bytes:y_bytes + uv_bytes])
            else:
                plane = vf.planes[0]
                if plane.line_size == self.w * 4 and plane.buffer_size >= self.frame_bytes:
                    if not _pread_into(fd, plane.buffer_ptr, self.frame_bytes, off):
                        self.close()
                        return None
                else:
                    if not _pread_into(fd, self.buf.ctypes.data, self.frame_bytes, off):
                        self.close()
                        return None
                    vf = av.VideoFrame.from_ndarray(self.buf, format="rgba")
            if not self._verify_seqlock(fd, pub, base, state):
                return None
            self.last_pub = pub
            return serial, self.w, self.h, self.fmt, vf
        except OSError:
            self.close()
            return None


def open_nvenc(w: int, h: int, pix_fmt: str, cfg: StreamCfg):
    import av
    rate_fps = cfg.fps or 105
    codec = av.codec.CodecContext.create("h264_nvenc", "w")
    codec.width, codec.height = w, h
    codec.pix_fmt = pix_fmt
    codec.time_base = fractions.Fraction(1, 1000)
    codec.framerate = fractions.Fraction(rate_fps, 1)
    codec.bit_rate = cfg.bitrate
    codec.gop_size = 60000  # infinite GOP: no periodic 1 s IDR spikes
    if pix_fmt == "nv12":
        codec.colorspace = 1       # BT.709
        codec.color_primaries = 1  # BT.709
        codec.color_trc = 1        # BT.709
        codec.color_range = 1      # MPEG limited range [16..235]
    codec.options = {
        "preset": NV_PRESETS[cfg.preset],
        "tune": "ull",
        "rc": "cbr",
        "zerolatency": "1",
        "delay": "0",
        "maxrate": str(cfg.bitrate),
        "bufsize": str(max(cfg.bitrate // 15, 250_000)),
        "forced-idr": "1",
        "profile": "high",
        "spatial-aq": "1" if NV_SPATIAL_AQ.get(cfg.preset, False) else "0",
        "aq-strength": "8",
    }
    codec.open()
    return codec


async def stream_headless(ws, sess: Session):
    """Read new frames from the DXVK ring in a parallel reader thread, encode directly with PyAV NVENC."""
    import av
    from av.video.frame import PictureType

    loop = asyncio.get_running_loop()
    pkt_q: asyncio.Queue = asyncio.Queue(maxsize=16)
    pending_lock = threading.Lock()
    pending = [0]
    worker_stop = threading.Event()
    next_source = [None]

    slot_cond = threading.Condition()
    pool = [None, None, None]
    enc_slot = [None]
    ready_slot = [None]
    ready_meta = [None]

    def _enqueue(item):
        try:
            pkt_q.put_nowait(item)
        except asyncio.QueueFull:
            if item is not None and item[0] == "vid":
                with pending_lock:
                    pending[0] = max(0, pending[0] - 1)

    def reader_worker():
        reader = RingReader(HEADLESS_FILE)
        try:
            while not worker_stop.is_set() and not sess.stop.is_set():
                with slot_cond:
                    es = enc_slot[0]
                    rs = ready_slot[0]
                w_slot = next(i for i in (0, 1, 2) if i != es and i != rs)

                def get_frame(w, h, fmt):
                    want_fmt = "nv12" if fmt == 1 else "rgba"
                    cur = pool[w_slot]
                    if cur is None or cur.width != w or cur.height != h or cur.format.name != want_fmt:
                        pool[w_slot] = av.VideoFrame(w, h, want_fmt)
                    return pool[w_slot]

                fr = reader.read_into_frame(get_frame)
                if fr is None:
                    time.sleep(0.0005)
                    continue
                seq, fw, fh, fmt, vf = fr
                ts_us = time.time_ns() // 1000
                pool[w_slot] = vf
                with slot_cond:
                    ready_slot[0] = w_slot
                    ready_meta[0] = (seq, fw, fh, fmt, ts_us)
                    slot_cond.notify()
        except Exception as e:
            if not worker_stop.is_set() and not sess.stop.is_set():
                print(f"headless reader error: {type(e).__name__}: {e}", flush=True)
        finally:
            reader.close()
            with slot_cond:
                slot_cond.notify_all()

    def encoder_worker():
        codec = None
        cur_fw = cur_fh = cur_fmt = cur_ver = -1
        cur_out_w = cur_out_h = 0
        cur_pix = "rgba"
        need_idr = True
        last_pts = -1
        next_enc_t = 0.0
        cached_disp = (W, H)
        last_frame_t = time.monotonic()
        last_sent_ts = 0
        base_lag_ms = None
        sent = 0
        total_bytes = 0
        throttled = 0
        enc_time_s = 0.0
        stat_t0 = time.monotonic()
        t_start = time.monotonic()

        try:
            while not worker_stop.is_set() and not sess.stop.is_set():
                with slot_cond:
                    if ready_slot[0] is None:
                        slot_cond.wait(timeout=0.05)
                    if ready_slot[0] is not None:
                        enc_slot[0] = ready_slot[0]
                        seq, fw, fh, fmt, frame_ts_us = ready_meta[0]
                        ready_slot[0] = None
                        ready_meta[0] = None
                        vf_src = pool[enc_slot[0]]
                        got_new = True
                    else:
                        got_new = False

                now = time.monotonic()
                if not got_new:
                    if SOURCE == "auto" and (now - last_frame_t) > 4.0:
                        print("headless: ring idle >4s, switching to x11", flush=True)
                        next_source[0] = "x11"
                        break
                    if sess.force_idr.is_set() and enc_slot[0] is not None and codec is not None:
                        vf_src = pool[enc_slot[0]]
                        fw, fh, fmt = cur_fw, cur_fh, cur_fmt
                        seq = 0
                        frame_ts_us = time.time_ns() // 1000
                    else:
                        continue
                else:
                    last_frame_t = now

                cfg_ver = sess.cfg.ver
                if fw != cur_fw or fh != cur_fh or fmt != cur_fmt or cfg_ver != cur_ver or codec is None:
                    dim_changed = (fw != cur_fw or fh != cur_fh)
                    codec = None
                    gc.collect()
                    out_w, out_h = scaled_dims(fw, fh, sess.cfg.scale)
                    cur_pix = "nv12" if fmt == 1 else "rgba"
                    codec = open_nvenc(out_w, out_h, cur_pix, sess.cfg)
                    cur_fw, cur_fh, cur_fmt, cur_ver = fw, fh, fmt, cfg_ver
                    cur_out_w, cur_out_h = out_w, out_h
                    need_idr = True
                    next_enc_t = now
                    sess.force_idr.clear()
                    if dim_changed:
                        sess.input_w = fw
                        sess.input_h = fh
                        sess.input_window = find_game_window(fw, fh)
                        sess.focus_win_dirty = bool(sess.input_window)
                        cached_disp = get_display_size()
                    dw, dh = cached_disp
                    print(f"headless: encoder {fw}x{fh} ({cur_pix}) -> {out_w}x{out_h} ({sess.cfg}), win={sess.input_window}", flush=True)
                    loop.call_soon_threadsafe(_enqueue, ("info", {
                        "t": "info", "source": "headless", "w": out_w, "h": out_h,
                        "fmt": cur_pix, "game_w": fw, "game_h": fh, "display_w": dw, "display_h": dh,
                        "bitrate": sess.cfg.bitrate, "preset": sess.cfg.preset,
                        "fps": sess.cfg.fps, "scale": sess.cfg.scale,
                    }))

                if sess.cfg.fps > 0 and not need_idr and not sess.force_idr.is_set():
                    if now < next_enc_t:
                        continue

                # Pre-encode backpressure: skip frames BEFORE NVENC so reference chain stays unbroken.
                force_now = need_idr or sess.force_idr.is_set()
                if not force_now:
                    with pending_lock:
                        q_n = pending[0]
                    if q_n >= 2:
                        throttled += 1
                        time.sleep(0.001)
                        continue
                    now_us = time.time_ns() // 1000
                    if sess.ack_ts > 0 and (now - sess.ack_rx) < 1.0 and (now_us - last_sent_ts) < 250_000:
                        lag_ms = (now_us - sess.ack_ts) / 1000.0
                        if base_lag_ms is None:
                            base_lag_ms = lag_ms
                        else:
                            base_lag_ms = min(base_lag_ms + 0.02, lag_ms)
                        if (lag_ms - base_lag_ms) > LAG_EXTRA_MS:
                            throttled += 1
                            time.sleep(0.002)
                            continue

                te0 = time.perf_counter()
                if (cur_out_w, cur_out_h) != (fw, fh):
                    vf = vf_src.reformat(width=cur_out_w, height=cur_out_h, format=cur_pix)
                else:
                    vf = vf_src
                pts = int((now - t_start) * 1000)
                if pts <= last_pts:
                    pts = last_pts + 1
                last_pts = pts
                vf.pts = pts
                if force_now:
                    vf.pict_type = PictureType.I
                    need_idr = False
                    sess.force_idr.clear()
                else:
                    vf.pict_type = PictureType.NONE

                pkts = codec.encode(vf)
                enc_time_s += time.perf_counter() - te0
                if sess.cfg.fps > 0:
                    step = 1.0 / sess.cfg.fps
                    next_enc_t = max(now - step, next_enc_t) + step

                for pkt in pkts:
                    payload = bytes(pkt)
                    is_key = bool(pkt.is_keyframe)
                    with pending_lock:
                        pending[0] += 1
                    loop.call_soon_threadsafe(_enqueue, ("vid", is_key, frame_ts_us, payload))
                    last_sent_ts = frame_ts_us
                    sent += 1
                    total_bytes += len(payload)
                    if sent % 300 == 0:
                        dt = max(0.001, time.monotonic() - stat_t0)
                        print(
                            f"headless: {sent} frames ({300 / dt:.1f} fps), "
                            f"{total_bytes * 8 / dt / 1e6:.1f} Mbps, "
                            f"enc {enc_time_s * 1000 / 300:.2f} ms/f, "
                            f"throttled {throttled}, ring seq {seq}",
                            flush=True,
                        )
                        stat_t0 = time.monotonic()
                        total_bytes = 0
                        throttled = 0
                        enc_time_s = 0.0
        except Exception as e:
            if not worker_stop.is_set() and not sess.stop.is_set():
                print(f"headless worker error: {type(e).__name__}: {e}", flush=True)
        finally:
            codec = None
            gc.collect()
            loop.call_soon_threadsafe(_enqueue, None)

    async def sender():
        try:
            while not sess.stop.is_set():
                item = await pkt_q.get()
                if item is None:
                    break
                kind = item[0]
                if kind == "info":
                    await sess.send_json(ws, item[1])
                elif kind == "vid":
                    _, is_key, ts_us, payload = item
                    try:
                        await sess.send_bytes(ws, struct.pack("<BQ", 1 if is_key else 0, ts_us) + payload)
                    finally:
                        with pending_lock:
                            pending[0] = max(0, pending[0] - 1)
        except Exception as e:
            if not sess.stop.is_set():
                print(f"headless sender ended: {type(e).__name__}: {e}", flush=True)
            sess.stop.set()

    async def overlay_watch():
        while not worker_stop.is_set() and not sess.stop.is_set():
            await asyncio.sleep(0.25)
            if sess.want_source == "headless":
                sess.want_source = None
            if sess.want_source == "x11":
                sess.want_source = None
                print("headless: user switched to x11 (Steam/Desktop)", flush=True)
                await asyncio.to_thread(focus_steam_window)
                next_source[0] = "x11"
                worker_stop.set()
                with slot_cond:
                    slot_cond.notify_all()
                break
            if SOURCE != "auto":
                continue
            if await asyncio.to_thread(steam_overlay_active):
                print("headless: Steam overlay/BPM active, switching to x11", flush=True)
                next_source[0] = "x11"
                worker_stop.set()
                with slot_cond:
                    slot_cond.notify_all()
                break

    r_thread = threading.Thread(target=reader_worker, daemon=True)
    e_thread = threading.Thread(target=encoder_worker, daemon=True)
    r_thread.start()
    e_thread.start()
    watch_task = asyncio.create_task(overlay_watch())
    try:
        await sender()
    finally:
        worker_stop.set()
        watch_task.cancel()
        with slot_cond:
            slot_cond.notify_all()
        await asyncio.to_thread(r_thread.join, 2.0)
        await asyncio.to_thread(e_thread.join, 2.0)
    if not sess.stop.is_set() and next_source[0] is None:
        await asyncio.sleep(0.3)
        return "x11" if SOURCE == "auto" else "headless"
    return None if sess.stop.is_set() else next_source[0]


async def stream_pattern(ws, sess: Session):
    import av
    from av.video.frame import PictureType

    codec, extradata = make_encoder()
    frame_t = fractions.Fraction(1, FPS)
    sent_frames = 0
    t0 = time.monotonic()
    try:
        i = 0
        while not sess.stop.is_set():
            target = t0 + i / FPS
            now = time.monotonic()
            if target > now:
                await asyncio.sleep(target - now)
            rgb = make_test_frame(i)
            frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
            frame = frame.reformat(width=W, height=H, format="yuv420p")
            frame.pts = i
            frame.time_base = frame_t
            if sess.force_idr.is_set() and i % 4 == 0:
                frame.pict_type = PictureType.I
            packets = codec.encode(frame)
            if sess.force_idr.is_set() and packets:
                sess.force_idr.clear()
            for pkt in packets:
                data = bytes(pkt)
                is_key = bool(pkt.is_keyframe)
                if is_key and extradata:
                    data = extradata + data
                ts_us = time.time_ns() // 1000
                header = struct.pack("<BQ", 1 if is_key else 0, ts_us)
                await sess.send_bytes(ws, header + data)
                sent_frames += 1
            i += 1
            if i % 300 == 0:
                elapsed = time.monotonic() - t0
                print(f"sent {sent_frames} frames in {elapsed:.1f}s ({sent_frames / elapsed:.1f} fps)", flush=True)
    except Exception as e:
        print(f"stream ended after {sent_frames} frames: {type(e).__name__}: {e}", flush=True)
    finally:
        codec = None


DISPLAY_LOCK = asyncio.Lock()
STEAM_LOCK = asyncio.Lock()
PAINTER_FLAG = "/tmp/ring_painter_enabled"
STREAM_TOKEN = os.environ.get("STREAM_TOKEN", "").strip()
STEAM_HOME = os.environ.get("STEAM_HOME", "/home/steam/.local/share/Steam")


def _auth_ok(token: str) -> bool:
    if not STREAM_TOKEN:
        return True
    return bool(token) and hmac.compare_digest(token, STREAM_TOKEN)


def _req_authed(req) -> bool:
    if not STREAM_TOKEN:
        return True
    auth = req.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return _auth_ok(auth[7:].strip())
    return _auth_ok(req.query_params.get("token", ""))


def _parse_loginusers(path: str) -> list[dict]:
    """Read AccountName/PersonaName only (never passwords or tokens)."""
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    users = []
    for m in re.finditer(r'"(\d{15,20})"\s*\{([^}]*)\}', txt, re.S):
        block = m.group(2)
        acc = re.search(r'"AccountName"\s+"([^"]*)"', block)
        per = re.search(r'"PersonaName"\s+"([^"]*)"', block)
        mr = re.search(r'"MostRecent"\s+"([^"]*)"', block)
        users.append({
            "steam_id": m.group(1),
            "account": acc.group(1) if acc else "",
            "persona": per.group(1) if per else "",
            "most_recent": (mr.group(1) == "1") if mr else False,
        })
    return users


def _steam_status() -> dict:
    r = subprocess.run(["pgrep", "-u", "steam", "-f", "steamwebhelper|ubuntu12_32/steam"],
                       capture_output=True, text=True, check=False)
    lu_path = os.path.join(STEAM_HOME, "config", "loginusers.vdf")
    return {
        "ok": True,
        "running": r.returncode == 0,
        "has_login": os.path.isfile(lu_path),
        "users": _parse_loginusers(lu_path),
    }


def _steam_clear_autologin(wipe_users: bool) -> dict:
    """Stop Steam, clear auto-login (or forget users + ssfn*), keep steamapps/, and restart Steam."""
    subprocess.run(["pkill", "-u", "steam", "-f", "steam"], check=False)
    time.sleep(2.5)
    subprocess.run(["pkill", "-9", "-u", "steam", "-f", "ubuntu12_32/steam|steamwebhelper"], check=False)
    time.sleep(0.5)

    cfg_path = os.path.join(STEAM_HOME, "config", "config.vdf")
    if os.path.isfile(cfg_path):
        try:
            txt = open(cfg_path, encoding="utf-8", errors="replace").read()
            txt2 = re.sub(r'("AutoLoginUser"\s+)"[^"]*"', r'\1""', txt)
            if txt2 != txt:
                open(cfg_path, "w", encoding="utf-8").write(txt2)
        except OSError:
            pass

    lu_path = os.path.join(STEAM_HOME, "config", "loginusers.vdf")
    if wipe_users:
        for p in [lu_path] + glob.glob(os.path.join(STEAM_HOME, "ssfn*")):
            try:
                os.unlink(p)
            except FileNotFoundError:
                pass
    elif os.path.isfile(lu_path):
        try:
            txt = open(lu_path, encoding="utf-8", errors="replace").read()
            txt = re.sub(r'("MostRecent"\s+)"[^"]*"', r'\1"0"', txt)
            txt = re.sub(r'("AllowAutoLogin"\s+)"[^"]*"', r'\1"0"', txt)
            open(lu_path, "w", encoding="utf-8").write(txt)
        except OSError:
            pass

    if os.path.isfile("/usr/local/bin/restart_steam.sh"):
        subprocess.Popen(
            ["bash", "-lc", "setsid nohup /usr/local/bin/restart_steam.sh >/tmp/steam-restart.log 2>&1 </dev/null &"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    return {"ok": True, "wiped": wipe_users}


def build_app():
    from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
    from fastapi.responses import HTMLResponse, JSONResponse

    app = FastAPI()

    @app.on_event("startup")
    async def _gp_watchdog():
        async def _loop():
            while True:
                GAMEPAD_SHM.expire_stale()
                await asyncio.sleep(1.0)
        asyncio.create_task(_loop())

    @app.get("/")
    async def index():
        if STREAM_TOKEN:
            return JSONResponse({"ok": False, "error": "Use the dashboard URL"}, status_code=403)
        return HTMLResponse(HTML)

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @app.get("/time")
    async def time_now(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        return {"us": time.time_ns() // 1000}

    @app.get("/api/painter")
    async def api_painter_get(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        return {"enabled": os.path.exists(PAINTER_FLAG)}

    @app.post("/api/painter")
    async def api_painter_set(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        body = await req.json()
        want = bool(body.get("enabled", False))
        if want:
            with open(PAINTER_FLAG, "w") as f:
                f.write("1\n")
        else:
            try:
                os.unlink(PAINTER_FLAG)
            except FileNotFoundError:
                pass
            subprocess.run(["pkill", "-f", "/usr/local/bin/ring_painter "], check=False)
        return {"ok": True, "enabled": os.path.exists(PAINTER_FLAG)}

    @app.get("/api/status")
    async def api_status(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        dw, dh = get_display_size()
        return {
            "display_w": dw,
            "display_h": dh,
            "ring_active": await is_ring_active(HEADLESS_FILE),
            "bitrate_default": BITRATE,
        }

    @app.get("/api/steam/status")
    async def api_steam_status(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        return await asyncio.to_thread(_steam_status)

    @app.post("/api/steam/switch")
    async def api_steam_switch(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        async with STEAM_LOCK:
            return await asyncio.to_thread(_steam_clear_autologin, False)

    @app.post("/api/steam/logout")
    async def api_steam_logout(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        async with STEAM_LOCK:
            return await asyncio.to_thread(_steam_clear_autologin, True)

    @app.post("/api/display")
    async def api_display(req: Request):
        if not _req_authed(req):
            return JSONResponse({"ok": False, "error": "unauthorized"}, status_code=401)
        body = await req.json()
        mode = str(body.get("mode", "")).lower()
        if mode in ("720", "720p"):
            arg, rw, rh = "720", 1280, 720
        elif mode in ("1080", "1080p"):
            arg, rw, rh = "1080", 1920, 1080
        else:
            return JSONResponse({"ok": False, "error": "invalid mode"}, status_code=400)
        async with DISPLAY_LOCK:
            proc = await asyncio.create_subprocess_exec(
                "/usr/local/bin/set_display_res.sh", arg,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=45)
            txt = out.decode("utf-8", "replace")
            if proc.returncode != 0:
                return JSONResponse({"ok": False, "error": txt[-400:]}, status_code=500)
            dw, dh = get_display_size()
            return {"ok": True, "w": dw, "h": dh, "restarted": "UNCHANGED" not in txt}

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        if not _auth_ok(ws.query_params.get("token", "")):
            await ws.close(code=1008)
            return
        await ws.accept()
        sess = Session()
        sess.input_w, sess.input_h = get_display_size()
        sess.xdo = await spawn_xtest_helper()
        input_task = asyncio.create_task(input_loop(ws, sess))
        audio_task = asyncio.create_task(audio_loop(ws, sess))
        rumble_task = asyncio.create_task(rumble_loop(ws, sess))

        # Give the browser a moment to send initial {"t":"cfg",...} before creating the encoder.
        for _ in range(15):
            if sess.cfg.ver > 0 or sess.stop.is_set():
                break
            await asyncio.sleep(0.01)

        try:
            source = SOURCE
            if source == "auto":
                if await asyncio.to_thread(steam_overlay_active):
                    source = "x11"
                elif await is_ring_active(HEADLESS_FILE):
                    if not await asyncio.to_thread(game_window_focused):
                        # Game running but Steam client/desktop is on top: bring DRG forward.
                        if await asyncio.to_thread(focus_game_window):
                            print("auto: focused game window on connect", flush=True)
                    await asyncio.to_thread(center_pointer)
                    source = "headless"
                else:
                    source = "x11"
            first_source = True
            while not sess.stop.is_set() and source is not None:
                if not first_source and sess.xdo and sess.xdo.stdin and not sess.xdo.stdin.is_closing():
                    try:
                        sess.xdo.stdin.write(b"x\n")
                        await sess.xdo.stdin.drain()
                    except Exception:
                        pass
                first_source = False
                sess.cur_source = source
                GAMEPAD_SHM.set_overlay_active(source == "x11")
                print(f"client stream (source={source}, {sess.cfg})", flush=True)
                if source == "pattern":
                    await stream_pattern(ws, sess)
                    source = None
                elif source == "headless":
                    source = await stream_headless(ws, sess)
                else:
                    source = await stream_x11(ws, sess)
        except WebSocketDisconnect:
            print("client disconnected", flush=True)
        finally:
            sess.stop.set()
            if not await asyncio.to_thread(steam_overlay_active):
                GAMEPAD_SHM.set_overlay_active(False)
            input_task.cancel()
            audio_task.cancel()
            rumble_task.cancel()
            try:
                if sess.xdo and sess.xdo.stdin:
                    sess.xdo.stdin.close()
            except Exception:
                pass
            if sess.xdo and sess.xdo.returncode is None:
                try:
                    await asyncio.wait_for(sess.xdo.wait(), timeout=1.0)
                except asyncio.TimeoutError:
                    sess.xdo.kill()
                    await sess.xdo.wait()
            print("client session closed", flush=True)

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(build_app(), host="0.0.0.0", port=8000, log_level="info")
