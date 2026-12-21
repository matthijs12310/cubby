(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const appShell = $("#appShell");
  const stage = $("#stage");
  const canvas = $("#c");
  const isAndroid = /Android/i.test(navigator.userAgent || "");
  const ctx = canvas.getContext("2d", isAndroid ? { alpha: false } : { alpha: false, desynchronized: true }) || canvas.getContext("2d");
  const hud = $("#hud");
  const stageOverlay = $("#stageOverlay");
  const stageOrb = $("#stageOrb");
  const stageLabel = $("#stageLabel");
  const stageSub = $("#stageSub");
  const stageExtra = $("#stageExtra");
  const stageHttpsBtn = $("#stageHttpsBtn");
  const statsBar = $("#statsBar");
  const statsDetail = $("#statsDetail");
  const gpSummary = $("#gpSummary");
  const gpStateEl = $("#gpState");
  const gmStateEl = $("#gmState");
  const toastEl = $("#toast");

  const daDrawerBody = $("#daDrawerBody"); // Settings page grid (desktop)
  const statusPill = $("#statusPill");
  const statusPillText = $("#statusPillText");
  const stageSteps = $("#stageSteps");
  const stageStepList = $("#stageStepList");
  const stageBarFill = $("#stageBarFill");
  const mobDrawer = $("#mobDrawer");
  const mobDrawerBody = $("#mobDrawerBody");
  const mobDrawerTitle = $("#mobDrawerTitle");
  const edgeHandle = $("#edgeHandle");
  const mobExitFsBtn = $("#mobExitFsBtn");
  const mobRail = $("#mobRail");

  const cards = {
    container: $("#cardContainer"),
    stream: $("#cardStream"),
    display: $("#cardDisplay"),
    info: $("#cardInfo"),
  };

  /* ---------------- Toast & Utilities ---------------- */
  let toastTimer = null;
  function toast(msg, isError = false, dur = 2800) {
    toastEl.textContent = msg;
    toastEl.className = "toast" + (isError ? " error" : "");
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastEl.hidden = true; }, dur);
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
  }

  /* ---------------- Layout & Mobile Rail State ---------------- */
  let layoutPref = localStorage.getItem("ms_layout_mode") || "auto";
  let activeLayout = "desktop";
  let mobTab = "none"; // none | power | video | info
  let mobFs = false;
  let railHidden = false;
  let railSummoned = false;
  let railAutoTimer = null;
  let edgeDimTimer = null;
  let gpFocusIdx = 0;

  /* ---------------- Desktop pages (Play / Steam / Settings) ---------------- */
  let currentView = "play";
  const views = {
    play: $("#viewPlay"), steam: $("#viewSteam"), settings: $("#viewSettings"),
    minecraft: $("#viewMinecraft"), windows: $("#viewWindows"),
  };

  // The page is kept in the address (#minecraft), so refresh, the back button and bookmarks work.
  const viewFromUrl = () => decodeURIComponent(location.hash.slice(1)).split("/")[0];

  function showView(name, addToHistory = true) {
    if (!views[name]) name = "play";
    if (addToHistory && name !== currentView) {
      history.pushState(null, "", name === "play" ? location.pathname : `#${name}`);
    }
    document.body.dataset.view = name;
    if (name !== "play" && currentView === "play" && typeof releaseAll === "function") releaseAll();
    currentView = name;
    for (const [k, el] of Object.entries(views)) el.hidden = k !== name;
    $$('.sidebar [data-act="nav"]').forEach((b) => {
      if (b.dataset.val === name) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
    // Handheld: server pages open as a full-screen page over the stage.
    const page = name === "minecraft" || name === "windows" ? name : "";
    if (page) document.body.dataset.page = page;
    else delete document.body.dataset.page;
    $$('.dc-thumb-rail [data-act="mob-page"]').forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.val === name)));
    document.dispatchEvent(new CustomEvent("mcg:view", { detail: name }));
  }

  // True when the desktop user is on a page other than Play (stream input is paused).
  function offPlay() {
    return activeLayout === "desktop" && currentView !== "play";
  }

  function detectLayout() {
    if (layoutPref === "desktop" || layoutPref === "mobile") return layoutPref;
    const coarse = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
    if (coarse || window.innerWidth <= 920 || (window.innerHeight <= 560 && window.innerWidth <= 1120)) {
      return "mobile";
    }
    return "desktop";
  }

  function syncSeg(segName, value) {
    const seg = document.querySelector(`.seg[data-seg="${segName}"]`);
    if (!seg) return;
    const btns = $$("button[data-val]", seg);
    const idx = Math.max(0, btns.findIndex((b) => b.dataset.val === String(value)));
    seg.style.setProperty("--n", btns.length);
    seg.style.setProperty("--i", idx);
    btns.forEach((b, i) => b.setAttribute("aria-pressed", String(i === idx)));
  }

  function mountCardsForLayout() {
    if (activeLayout === "desktop") {
      daDrawerBody.append(cards.stream, cards.display, cards.container, cards.info);
      Object.values(cards).forEach((el) => { el.hidden = false; });
    } else {
      mobDrawerBody.append(cards.container, cards.stream, cards.display, cards.info);
      updateMobDrawerVisibility();
    }
  }

  function updateMobDrawerVisibility() {
    cards.container.hidden = mobTab !== "power";
    cards.stream.hidden = mobTab !== "video";
    cards.display.hidden = mobTab !== "video";
    cards.info.hidden = mobTab !== "info";

    const titles = { power: "Machine", video: "Stream & display", info: "Controller & stats" };
    mobDrawerTitle.textContent = titles[mobTab] || "";
    mobDrawer.hidden = (activeLayout !== "mobile" || mobTab === "none");

    $("#mobPowerBtn").setAttribute("aria-pressed", String(mobTab === "power"));
    $("#mobVideoBtn").setAttribute("aria-pressed", String(mobTab === "video"));
    $("#mobInfoBtn").setAttribute("aria-pressed", String(mobTab === "info"));
  }

  function syncMobileRailClasses() {
    const isMob = activeLayout === "mobile";
    const activeHidden = isMob && mobFs && railHidden && !railSummoned;
    const activeSummoned = isMob && mobFs && railSummoned;

    appShell.classList.toggle("rail-hidden", activeHidden);
    appShell.classList.toggle("rail-summoned", activeSummoned);
    edgeHandle.hidden = !activeHidden;
    mobExitFsBtn.hidden = !(isMob && mobFs);
    $("#mobPlayBtn").setAttribute("aria-pressed", String(isMob && mobFs));

    if (activeHidden) {
      edgeHandle.classList.remove("dim");
      clearTimeout(edgeDimTimer);
      edgeDimTimer = setTimeout(() => edgeHandle.classList.add("dim"), 2000);
    }
  }

  function isMobileRailVisible() {
    return activeLayout === "mobile" && (!mobFs || railSummoned || !railHidden);
  }

  function isMobileUiFocused() {
    return activeLayout === "mobile" && (mobTab !== "none" || !mobFs || railSummoned);
  }

  function resetRailAutoHide() {
    clearTimeout(railAutoTimer);
    if (activeLayout === "mobile" && mobFs && railSummoned && mobTab === "none") {
      railAutoTimer = setTimeout(() => {
        if (activeLayout === "mobile" && mobFs && railSummoned && mobTab === "none") {
          hideRail();
        }
      }, 8000);
    }
  }

  function enterMobilePlay() {
    mobTab = "none";
    updateMobDrawerVisibility();
    mobFs = true;
    railHidden = true;
    railSummoned = false;
    clearTimeout(railAutoTimer);
    syncMobileRailClasses();
    clearGpFocus();
    if (!document.fullscreenElement && appShell.requestFullscreen) {
      try {
        const p = appShell.requestFullscreen({ navigationUI: "hide" });
        if (p && p.catch) p.catch(() => {});
      } catch (_) {}
    }
    canvas.focus();
    ensureAudio();
    toast("Menu: hold Select+Start or swipe/tap left edge", false, 2600);
  }

  function exitMobileFullscreen() {
    mobFs = false;
    railHidden = false;
    railSummoned = false;
    clearTimeout(railAutoTimer);
    if (document.fullscreenElement === appShell) {
      document.exitFullscreen().catch(() => {});
    }
    syncMobileRailClasses();
    applyGpFocus();
  }

  function summonRail() {
    if (activeLayout !== "mobile") return;
    railHidden = false;
    railSummoned = true;
    releaseAll();
    syncMobileRailClasses();
    applyGpFocus();
    resetRailAutoHide();
  }

  function hideRail() {
    if (activeLayout !== "mobile" || !mobFs) return;
    mobTab = "none";
    updateMobDrawerVisibility();
    railHidden = true;
    railSummoned = false;
    clearTimeout(railAutoTimer);
    syncMobileRailClasses();
    clearGpFocus();
    canvas.focus();
  }

  function setMobTab(next) {
    if (mobFs && !railSummoned && railHidden) summonRail();
    mobTab = (mobTab === next) ? "none" : next;
    updateMobDrawerVisibility();
    gpFocusIdx = 0;
    applyGpFocus();
    resetRailAutoHide();
  }

  function applyLayout(force = false) {
    const next = detectLayout();
    if (!force && next === activeLayout) return;
    activeLayout = next;
    document.body.setAttribute("data-layout", activeLayout);
    if (activeLayout === "desktop") {
      mobTab = "none";
      railSummoned = false;
      clearTimeout(railAutoTimer);
      clearGpFocus();
    } else if (currentView !== "minecraft" && currentView !== "windows") {
      showView("play", false); // the phone layout has no separate Steam and Settings pages
    }
    mountCardsForLayout();
    syncMobileRailClasses();
    syncSeg("layoutPref", layoutPref);
    $("#valLayout").textContent = layoutPref === "auto" ? "Auto" : (layoutPref === "desktop" ? "Desktop" : "Handheld");
    if (activeLayout === "mobile" && isMobileRailVisible()) applyGpFocus();
  }

  window.addEventListener("resize", () => applyLayout(false));
  if (window.matchMedia) {
    for (const q of ["(max-width: 920px)", "(pointer: coarse)"]) {
      try { window.matchMedia(q).addEventListener("change", () => applyLayout(false)); } catch (_) {}
    }
  }

  /* ---------------- Stream & Container State ---------------- */
  const cfg = {
    bitrate: localStorage.getItem("ms_bitrate") || "20000000",
    preset: localStorage.getItem("ms_preset") || "balanced",
    fps: localStorage.getItem("ms_fps") || "0",
    scale: localStorage.getItem("ms_scale") || "0",
    dispres: "1080",
  };
  let modalState = {
    status: "stopped",
    gpu: "A10",
    app_id: null,
    stream_url: null,
    ws_url: null,
    ssh_cmd: null,
    stream_ready: false,
    step: "Checking…",
    error: null,
  };
  let statusKnown = false; // false until the first /api/modal/status reply
  let startAfterProbe = false; // Start was pressed before this workspace's GPU check finished
  let painterEnabled = false;
  let dismissInsecureOverlay = false;

  function updateSettingLabels() {
    $("#valBitrate").textContent = (Number(cfg.bitrate) / 1000000) + " Mbps";
    $("#valPreset").textContent = cfg.preset === "quality" ? "High" : (cfg.preset[0].toUpperCase() + cfg.preset.slice(1));
    $("#valFps").textContent = cfg.fps === "0" ? "Max" : cfg.fps + " fps";
    $("#valScale").textContent = cfg.scale === "0" ? "Native" : cfg.scale + "p";
    $("#valDispres").textContent = cfg.dispres + "p";
    $("#sumBitrate").textContent = $("#valBitrate").textContent;
    $("#sumPreset").textContent = $("#valPreset").textContent;
    $("#sumDisplay").textContent = $("#valDispres").textContent;
    syncSeg("bitrate", cfg.bitrate);
    syncSeg("preset", cfg.preset);
    syncSeg("fps", cfg.fps);
    syncSeg("scale", cfg.scale);
    syncSeg("dispres", cfg.dispres);
  }

  function renderModalUi() {
    const st = modalState.status || "stopped";
    const gpu = modalState.gpu || "A10";
    const running = st === "running" && modalState.stream_ready;
    const isError = st === "error";
    const isBuilding = st === "building";

    cards.container.setAttribute("data-down", String(isError));

    const mobPower = $("#mobPowerBtn");
    mobPower.classList.toggle("down", isError);
    mobPower.classList.toggle("starting", st === "starting" || st === "stopping" || isBuilding);

    const disStart = st !== "stopped" && st !== "error";
    // On hold: the orb checks GPU support again instead of starting.
    stageOrb.dataset.act = st === "unavailable" ? "gaming-check" : "start";
    const onHold = st === "probing" || st === "unavailable" || st === "disabled";
    const disStop = st === "stopped" || st === "stopping" || isBuilding || onHold;
    const disStream = !running;
    $$('[data-act="start"]').forEach((b) => { b.disabled = disStart; });
    $$('[data-act="stop"]').forEach((b) => { b.disabled = disStop; });
    $$('[data-act="gamemode"], [data-act="toggleview"], [data-act="reconnect"], [data-act="steam-switch"], [data-act="steam-logout"]').forEach((b) => { b.disabled = disStream; });
    $("#applyResBtn").disabled = disStream;

    const pillState = running ? "running" : (st === "running" ? "starting" : st);
    const pillText = {
      running: "Running", starting: "Starting", building: "Building", stopping: "Stopping", error: "Error",
      probing: "Checking", unavailable: "On hold", disabled: "Off",
    }[pillState] || "Stopped";
    statusPill.dataset.state = pillState;
    statusPillText.textContent = pillText;
    $("#topMachine").textContent = modalState.region ? `${gpu} · ${modalState.region}` : gpu;
    $("#tileGpu").textContent = gpu;
    $("#tileRegion").textContent = modalState.region || "—";
    renderSessionTimer();
    if (!running) $("#tileLatency").textContent = "—";

    const regTxt = modalState.region ? ` · Region: ${modalState.region}` : "";
    $("#containerMeta").textContent = `App: ${modalState.app_id || modalState.call_id || "none"} · GPU: ${gpu}${regTxt}`;
    $("#sshCode").textContent = modalState.ssh_cmd || "No active SSH host";
    $("#copySshBtn").disabled = !modalState.ssh_cmd;

    const directBtn = $("#directHttpsBtn");
    if (modalState.stream_url) {
      directBtn.href = modalState.stream_url;
      directBtn.hidden = false;
    } else {
      directBtn.hidden = true;
    }

    renderStageOverlay();
    syncStreamLifecycle();
  }

  /* ---------------- Session timer + boot/build steps ---------------- */
  function fmtDur(sec) {
    sec = Math.max(0, Math.floor(sec));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
  }

  function renderSessionTimer() {
    const st = modalState.status;
    const t0 = Number(modalState.started_at) || 0;
    $("#tileSession").textContent = (t0 && (st === "running" || st === "starting")) ? fmtDur(Date.now() / 1000 - t0) : "—";
  }

  // Build steps follow the messages dash_app.build_gpu writes.
  const BUILD_STEPS = [
    ["Start build", /starting gpu image build/i],
    ["Build image", /building gpu image/i],
    ["Install packages", /system packages/i],
    ["Compile headless DXVK", /dxvk/i],
    ["Install GE-Proton", /proton/i],
    ["Save image", /saving/i],
    ["Finalize app", /finaliz/i],
  ];
  // Boot steps follow the session the GPU host writes.
  const BOOT_STEPS = ["Allocate GPU", "Start Steam & streamer", "Connect stream"];

  const stepClock = { kind: "", idx: -1, t0: 0, stepT0: 0, times: [] };

  function currentSteps() {
    const st = modalState.status;
    if (st === "building") {
      let idx = BUILD_STEPS.findIndex(([, re]) => re.test(modalState.step || ""));
      if (stepClock.kind === "build") idx = Math.max(idx, stepClock.idx); // build log can jump back
      return { kind: "build", labels: BUILD_STEPS.map(([l]) => l), idx: Math.max(0, idx) };
    }
    if (st === "starting" || (st === "running" && !modalState.stream_ready)) {
      const idx = st === "running" ? 2 : (modalState.stream_url ? 1 : 0);
      return { kind: "boot", labels: BOOT_STEPS, idx };
    }
    return null;
  }

  function renderSteps() {
    const cur = currentSteps();
    if (!cur) {
      stepClock.kind = "";
      stageSteps.hidden = true;
      return null;
    }
    const now = Date.now();
    if (stepClock.kind !== cur.kind) {
      const t0 = cur.kind === "build" ? Number(modalState.build && modalState.build.started_at) : Number(modalState.started_at);
      stepClock.kind = cur.kind;
      stepClock.t0 = t0 ? t0 * 1000 : now;
      stepClock.idx = -1;
      stepClock.times = [];
    }
    if (cur.idx > stepClock.idx) {
      if (stepClock.idx < 0) {
        stepClock.stepT0 = stepClock.t0;
      } else {
        stepClock.times[stepClock.idx] = (now - stepClock.stepT0) / 1000; // skipped steps get no time
        stepClock.stepT0 = now;
      }
      stepClock.idx = cur.idx;
    }
    stageStepList.innerHTML = cur.labels.map((label, i) => {
      const cls = i < cur.idx ? "done" : (i === cur.idx ? "now" : "");
      let t = "";
      if (i < cur.idx && stepClock.times[i] != null) t = fmtDur(stepClock.times[i]);
      else if (i === cur.idx) t = fmtDur((now - stepClock.stepT0) / 1000);
      return `<li class="${cls}"><span>${esc(label)}</span><span class="t">${t}</span></li>`;
    }).join("");
    const n = cur.labels.length;
    stageBarFill.style.width = `${Math.round(((cur.idx + 0.5) / n) * 100)}%`;
    stageSteps.hidden = false;
    return { ...cur, n, elapsed: (now - stepClock.t0) / 1000 };
  }

  setInterval(() => {
    renderSessionTimer();
    const st = modalState.status;
    if (st === "building" || st === "starting") renderStageOverlay();
  }, 1000);

  let overlayHideTimer = null;
  function renderStageOverlay() {
    const st = modalState.status || "stopped";
    const ready = st === "running" && modalState.stream_ready;
    clearTimeout(overlayHideTimer);

    if (ready) {
      stepClock.kind = "";
      stageSteps.hidden = true;
      if (!("VideoDecoder" in window) && !dismissInsecureOverlay) {
        stageOverlay.hidden = false;
        stageOverlay.classList.remove("is-hidden");
        stageOverlay.dataset.state = "insecure";
        stageOrb.disabled = true;
        stageLabel.textContent = "HTTPS required for stream";
        stageSub.textContent = "";
        if (modalState.stream_url) {
          stageHttpsBtn.href = modalState.stream_url;
          stageHttpsBtn.hidden = false;
        } else {
          stageHttpsBtn.hidden = true;
        }
        stageExtra.hidden = false;
        return;
      }
      stageOverlay.dataset.state = "running";
      stageSub.textContent = "";
      stageExtra.hidden = true;
      stageOverlay.classList.add("is-hidden");
      overlayHideTimer = setTimeout(() => {
        if (modalState.status === "running" && modalState.stream_ready) stageOverlay.hidden = true;
      }, 280);
      return;
    }

    if (stageOverlay.hidden) {
      stageOverlay.hidden = false;
      void stageOverlay.offsetWidth;
    }
    stageOverlay.classList.remove("is-hidden");
    stageExtra.hidden = true;

    const gpu = modalState.gpu || "A10";
    const steps = renderSteps();
    if (!statusKnown) {
      stageOverlay.dataset.state = "checking";
      stageOrb.disabled = true;
      stageLabel.textContent = "";
      stageSub.textContent = "Checking machine…";
    } else if (steps) {
      stageOverlay.dataset.state = "starting";
      stageOrb.disabled = true;
      const building = steps.kind === "build";
      stageOrb.setAttribute("aria-label", building ? "Building GPU image" : "Starting machine");
      stageLabel.textContent = building ? "Building GPU image" : `Starting your ${gpu}`;
      stageSub.textContent = `step ${steps.idx + 1} of ${steps.n} · ${fmtDur(steps.elapsed)}` + (building ? " · about 5 min, one time" : "");
    } else if (st === "probing") {
      stageOverlay.dataset.state = "starting";
      stageOrb.disabled = true;
      stageOrb.setAttribute("aria-label", "Checking GPU support");
      stageLabel.textContent = "Checking GPU support";
      stageSub.textContent = "one time per Modal workspace · about 30 s";
    } else if (st === "unavailable") {
      stageOverlay.dataset.state = "hold";
      stageOrb.disabled = false;
      stageOrb.setAttribute("aria-label", "Check GPU support again");
      stageLabel.textContent = "Cloud gaming is on hold";
      stageSub.textContent = "Modal doesn't allow GPU graphics on this workspace yet. Click to check again.";
    } else if (st === "disabled") {
      stageOverlay.dataset.state = "hold";
      stageOrb.disabled = true;
      stageOrb.setAttribute("aria-label", "Cloud gaming is off");
      stageLabel.textContent = "Cloud gaming is off";
      stageSub.textContent = "Turned off in setup (--cloud-gaming off)";
    } else if (st === "stopping") {
      stageOverlay.dataset.state = "stopping";
      stageOrb.disabled = true;
      stageOrb.setAttribute("aria-label", "Stopping machine");
      stageLabel.textContent = "Stopping";
      stageSub.textContent = "";
    } else if (st === "error") {
      stageOverlay.dataset.state = "error";
      stageOrb.disabled = false;
      stageOrb.setAttribute("aria-label", "Retry start");
      stageLabel.textContent = modalState.error || "Start failed";
      stageSub.textContent = "Click to try again";
    } else {
      stageOverlay.dataset.state = "stopped";
      stageOrb.disabled = false;
      stageOrb.setAttribute("aria-label", `Start your ${gpu}`);
      stageLabel.textContent = `Start your ${gpu}`;
      stageSub.textContent = "Billed per second while running";
    }
  }

  let statusPollInFlight = false;
  let pollTimer = null;
  async function fetchModalStatus(fresh = false) {
    if (statusPollInFlight) return;
    statusPollInFlight = true;
    try {
      const r = await fetch("/api/modal/status" + (fresh ? "?fresh=1" : ""), { cache: "no-store" });
      if (r.status === 401) { location.href = "/login" + location.hash; return; }
      if (!r.ok) throw new Error("HTTP " + r.status);
      modalState = await r.json();
      statusKnown = true;
      if (startAfterProbe && modalState.status !== "probing") {
        // The GPU check finished: start the machine the user asked for, if the workspace allows it.
        startAfterProbe = false;
        if (modalState.status === "stopped") setTimeout(() => triggerContainer("start"), 0);
      }
      if (modalState.status === "running" && modalState.stream_ready) {
        fetchRemoteStatus();
      }
      renderModalUi();
    } catch (_) {
      statsBar.textContent = "Hub unreachable";
    } finally {
      statusPollInFlight = false;
      scheduleNextStatusPoll();
    }
  }

  function scheduleNextStatusPoll() {
    clearTimeout(pollTimer);
    const fast = ["building", "starting", "stopping", "probing"].includes(modalState.status) || modalState.op_in_progress;
    pollTimer = setTimeout(() => {
      if (document.visibilityState === "visible") fetchModalStatus(false);
    }, fast ? 2000 : 7000);
  }

  async function fetchRemoteStatus() {
    try {
      const r = await fetch("/api/modal/proxy/painter", { cache: "no-store" });
      if (r.ok) {
        const j = await r.json();
        painterEnabled = Boolean(j.enabled);
        $("#painterSwitch").setAttribute("aria-checked", String(painterEnabled));
      }
    } catch (_) {}
    try {
      const r = await fetch("/api/modal/proxy/status", { cache: "no-store" });
      if (r.ok) {
        const j = await r.json();
        if (j.display_h === 720 || j.display_h === 1080) {
          cfg.dispres = String(j.display_h);
          updateSettingLabels();
        }
      }
    } catch (_) {}
  }

  async function triggerContainer(action) {
    modalState = {
      ...modalState,
      status: action === "stop" ? "stopping" : "starting",
      stream_ready: false,
      op_in_progress: true,
      step: action === "stop" ? "Stopping..." : "Launching Modal A10 container...",
      error: null,
    };
    renderModalUi();
    try {
      const r = await fetch(`/api/modal/${action}`, { method: "POST" });
      const j = await r.json().catch(() => ({}));
      if (j.state) modalState = j.state;
      if (action === "start" && modalState.status === "probing") startAfterProbe = true;
      renderModalUi();
      scheduleNextStatusPoll();
      if (!r.ok && j.error) {
        toast(j.error, true);
      }
    } catch (e) {
      toast("Modal command failed", true);
    }
  }

  /* ---------------- WebCodecs Video + Web Audio + Stream WS ---------------- */
  let decoder = null;
  let activeCodec = "";
  let waitingKey = true;
  let ws = null;
  let activeWsUrl = "";
  let frames = 0, bytes = 0, lastStatsT = performance.now(), lastFrameT = 0;
  let fps = 0, kbps = 0, dropCount = 0;
  let lastKeyframeReq = 0, lastAckT = 0;
  let clockOffsetUs = null, latEmaMs = null, latMinMs = null;
  let streamInfo = "";
  let reconnTimer = null, reconnDelay = 800, lastStreamKey = "";
  let overlaySource = false, curSource = "x11";

  function clientNowUs() { return (performance.timeOrigin + performance.now()) * 1000; }

  function currentCfg() {
    return {
      t: "cfg",
      bitrate: Number(cfg.bitrate),
      preset: cfg.preset,
      fps: Number(cfg.fps),
      scale: Number(cfg.scale),
    };
  }

  function sendCfg() {
    localStorage.setItem("ms_bitrate", cfg.bitrate);
    localStorage.setItem("ms_preset", cfg.preset);
    localStorage.setItem("ms_fps", cfg.fps);
    localStorage.setItem("ms_scale", cfg.scale);
    if (ws && ws.readyState === 1) ws.send(JSON.stringify(currentCfg()));
  }

  let syncingClock = false;
  async function syncClock() {
    if (syncingClock || modalState.status !== "running") return;
    syncingClock = true;
    let best = null;
    for (let i = 0; i < 4; i++) {
      const t0 = clientNowUs();
      try {
        const r = await fetch("/api/modal/proxy/time", { cache: "no-store" });
        if (!r.ok) break;
        const j = await r.json();
        const t1 = clientNowUs();
        const rtt = t1 - t0;
        const off = j.us - (t0 + rtt / 2);
        if (!best || rtt < best.rtt) best = { rtt, off };
      } catch (_) { break; }
      await new Promise((res) => setTimeout(res, 30));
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
      error: () => {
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

    if (modalState.status !== "running" || !modalState.stream_ready) {
      const msg = modalState.status === "building" ? (modalState.step || "Building GPU image…")
        : modalState.status === "starting" ? (modalState.step || "Starting…")
        : modalState.status === "stopping" ? "Stopping machine…"
        : modalState.status === "error" ? (modalState.error || "Container error")
        : "Machine stopped";
      statsBar.textContent = msg;
      statsDetail.textContent = msg;
      return;
    }

    const age = lastFrameT ? Math.round(now - lastFrameT) : -1;
    const lat = latEmaMs === null ? "-" : `${latEmaMs.toFixed(0)} ms (min ${latMinMs.toFixed(0)})`;
    const ast = audioCtx ? `${audioRate}/s ${audioCtx.state}` : "off";
    const src = streamInfo ? `${streamInfo} · ` : "";
    const shortTxt = `${src}${fps.toFixed(1)} fps · ${(kbps / 1000).toFixed(1)} Mbps · RTT ${lat} · audio ${ast}`;
    const longTxt = `${src}fps ${fps.toFixed(1)} | ${(kbps / 1000).toFixed(1)} Mbps | resyncs ${dropCount} | latency ${lat} | age ${age} ms | queue ${decoder ? decoder.decodeQueueSize : "-"} | audio ${ast}`;
    statsBar.textContent = shortTxt;
    statsDetail.textContent = longTxt;
    $("#tileLatency").textContent = latEmaMs === null ? "—" : `${latEmaMs.toFixed(0)} ms`;
  }, 1000);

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
    if (nextAudioT > now + 0.15) return;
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

  function disconnectStream() {
    if (reconnTimer) { clearTimeout(reconnTimer); reconnTimer = null; }
    if (ws) { try { ws.onclose = null; ws.close(); } catch (_) {} ws = null; }
    activeWsUrl = "";
    if (decoder) { try { decoder.close(); } catch (_) {} decoder = null; }
    activeCodec = "";
    waitingKey = true;
    lastStreamKey = "";
    $("#reconnectBtn").hidden = true;
  }

  function syncStreamLifecycle() {
    const wantConnect = modalState.status === "running" && modalState.stream_ready && modalState.ws_url && ("VideoDecoder" in window);
    if (!wantConnect) {
      if (ws || activeWsUrl) disconnectStream();
      return;
    }
    if (activeWsUrl !== modalState.ws_url || (!ws && !reconnTimer)) {
      reconnDelay = 800;
      connectStream(modalState.ws_url);
    }
  }

  function connectStream(wsUrl) {
    if (!wsUrl || !("VideoDecoder" in window)) return;
    if (reconnTimer) { clearTimeout(reconnTimer); reconnTimer = null; }
    if (ws) { try { ws.onclose = null; ws.close(); } catch (_) {} ws = null; }
    activeWsUrl = wsUrl;
    waitingKey = true;
    $("#reconnectBtn").hidden = true;
    syncClock();

    let fullUrl = wsUrl;
    if (modalState.stream_token && !/[?&]token=/.test(fullUrl)) {
      fullUrl += (fullUrl.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(modalState.stream_token);
    }
    ws = new WebSocket(fullUrl);
    ws.binaryType = "arraybuffer";

    ws.onopen = () => {
      reconnDelay = 800;
      $("#reconnectBtn").hidden = true;
      statsBar.textContent = "Connected, waiting for keyframe…";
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
            const viewTxt = curSource === "headless" ? "Switch to Steam / Desktop" : "Back to Game";
            $$('[data-label="toggleview"]').forEach((el) => { el.textContent = viewTxt; });
            $$('[data-label="mobsteam"]').forEach((el) => { el.textContent = curSource === "headless" ? "Steam" : "Game"; });
            $("#mobSteamBtn").setAttribute("aria-pressed", String(curSource === "x11"));
            if (overlaySource && document.pointerLockElement === canvas) document.exitPointerLock();

            const sk = `${m.source}:${m.w}x${m.h}`;
            if (lastStreamKey && sk !== lastStreamKey) {
              if (decoder) { try { decoder.close(); } catch (_) {} decoder = null; }
              activeCodec = "";
              waitingKey = true;
            }
            lastStreamKey = sk;
            streamInfo = `${m.source} ${m.w}x${m.h}`;
            if (m.display_h === 720 || m.display_h === 1080) {
              cfg.dispres = String(m.display_h);
              updateSettingLabels();
            }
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
      } catch (_) {
        activeCodec = "";
        waitingKey = true;
      }
    };

    ws.onclose = () => {
      if (decoder) { try { decoder.close(); } catch (_) {} decoder = null; }
      activeCodec = "";
      waitingKey = true;
      lastStreamKey = "";
      if (modalState.status === "running" && modalState.stream_ready && modalState.ws_url) {
        $("#reconnectBtn").hidden = false;
        const sec = (reconnDelay / 1000).toFixed(1);
        statsBar.textContent = `Disconnected — reconnecting in ${sec} s…`;
        reconnTimer = setTimeout(() => { reconnTimer = null; connectStream(modalState.ws_url); }, reconnDelay);
        reconnDelay = Math.min(3000, Math.round(reconnDelay * 1.5));
      }
    };
  }

  /* ---------------- Keyboard, Mouse & Game Mode ---------------- */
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

  function canvasCoords(e) {
    const r = canvas.getBoundingClientRect();
    if (!r.width || !r.height) return [0, 0];
    return [
      Math.max(0, Math.min(canvas.width, Math.round((e.clientX - r.left) * canvas.width / r.width))),
      Math.max(0, Math.min(canvas.height, Math.round((e.clientY - r.top) * canvas.height / r.height))),
    ];
  }

  let gameMode = false, kbLocked = false, lockErr = "", lockMode = "";
  function locked() { return document.pointerLockElement === canvas; }

  function updateGameState() {
    const fs = !!document.fullscreenElement;
    const st = `Game mode: ${gameMode ? "ON" : "off"} | fullscreen: ${fs ? "yes" : "no"} | mouse lock: ` +
      `${locked() ? "yes" + (lockMode ? " (" + lockMode + ")" : "") : "no"} | keyboard lock: ` +
      `${kbLocked ? "yes" : "no"}${lockErr ? " | error: " + lockErr : ""}`;
    gmStateEl.textContent = st + ". Leave Game mode: Shift+Esc (or hold Esc 2 s).";
    $("#gameBtn").setAttribute("aria-pressed", String(gameMode));
    $$('[data-label="gamemode"]').forEach((el) => { el.textContent = gameMode ? "Exit Game mode" : "Game mode"; });

    if (gameMode && !locked() && !overlaySource) {
      hud.textContent = "Click picture to lock mouse · Shift+Esc exits" + (lockErr ? " (" + lockErr + ")" : "");
    } else if (gameMode && fs && !kbLocked) {
      hud.textContent = "Keyboard Lock inactive: Esc leaves fullscreen.";
    } else {
      hud.textContent = "";
    }
  }

  function requestLock() {
    if (locked()) return;
    lockErr = "";
    let p;
    try { p = canvas.requestPointerLock({ unadjustedMovement: true }); lockMode = "raw"; }
    catch (_) { p = null; lockMode = ""; }
    const plain = () => {
      lockMode = "";
      try {
        const q = canvas.requestPointerLock();
        if (q && q.catch) q.catch((e) => { lockErr = "pointer lock: " + (e && e.name || e); updateGameState(); });
      } catch (e) { lockErr = "pointer lock: " + (e && e.name || e); updateGameState(); }
    };
    if (p && p.catch) p.catch((e) => { lockErr = "raw lock: " + (e && e.name || e); plain(); updateGameState(); });
    else if (!p && lockMode !== "raw") plain();
  }

  async function lockKeyboard() {
    kbLocked = false;
    if (!(navigator.keyboard && navigator.keyboard.lock)) return;
    try { await navigator.keyboard.lock(); kbLocked = true; }
    catch (_) {
      try { await navigator.keyboard.lock(["Escape"]); kbLocked = true; }
      catch (e2) { lockErr = "keyboard lock: " + (e2 && e2.name || e2); }
    }
  }

  function enterGameMode() {
    if (modalState.status !== "running") return;
    showView("play");
    gameMode = true;
    requestLock();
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
    if (document.fullscreenElement === stage) document.exitFullscreen().catch(() => {});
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
    lockErr = lockErr || "pointer lock refused";
    updateGameState();
  });
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement) {
      if (gameMode) exitGameMode();
      if (activeLayout === "mobile" && mobFs) exitMobileFullscreen();
    } else if (gameMode && !kbLocked) {
      lockKeyboard().then(updateGameState);
    }
    updateGameState();
  });

  let pendingMove = null, moveScheduled = false;
  let relX = 0, relY = 0, relTimer = null, lastRelSent = 0;
  function flushRel(force) {
    if (relTimer) { clearTimeout(relTimer); relTimer = null; }
    const now = performance.now();
    const wait = force ? 0 : Math.max(0, 4 - (now - lastRelSent));
    if (wait > 0) { relTimer = setTimeout(() => flushRel(true), wait); return; }
    const dx = Math.trunc(relX), dy = Math.trunc(relY);
    relX -= dx; relY -= dy;
    if (dx || dy) {
      lastRelSent = now;
      sendInput({ t: "mr", dx, dy });
    }
  }

  canvas.addEventListener("mousemove", (e) => {
    if (!ws || ws.readyState !== 1) return;
    if (document.pointerLockElement === canvas) {
      relX += e.movementX || 0;
      relY += e.movementY || 0;
      flushRel(false);
      return;
    }
    if (gameMode && !locked() && !overlaySource) return;
    if (offPlay() || (activeLayout === "mobile" && mobTab !== "none")) return;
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

  const BTN_MAP = [1, 2, 3, 8, 9];
  const heldButtons = new Set();
  canvas.addEventListener("mousedown", (e) => {
    if (activeLayout === "mobile" && mobFs && railSummoned && mobTab === "none") {
      hideRail();
      return;
    }
    if (activeLayout === "mobile" && mobTab !== "none") {
      setMobTab("none");
      return;
    }
    if (document.activeElement !== canvas) canvas.focus();
    e.preventDefault();
    if (!ws || ws.readyState !== 1) return;
    if (gameMode && !locked() && !overlaySource) {
      requestLock();
      if (document.fullscreenElement && !kbLocked) lockKeyboard().then(updateGameState);
      return;
    }
    const b = BTN_MAP[e.button] || (e.button + 1);
    if (locked()) flushRel(true);
    heldButtons.add(b);
    if (!locked()) {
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
  window.addEventListener("auxclick", (e) => { if (gameMode || locked()) e.preventDefault(); });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("wheel", (e) => {
    if (!ws || ws.readyState !== 1 || offPlay() || mobTab !== "none") return;
    e.preventDefault();
    const [x, y] = canvasCoords(e);
    const b = e.deltaY < 0 ? 4 : 5;
    const n = Math.min(5, Math.max(1, Math.round(Math.abs(e.deltaY) / 100)));
    if (!locked() && (!gameMode || overlaySource)) sendInput({ t: "mm", x, y, cw: canvas.width, ch: canvas.height });
    sendInput({ t: "mw", b, n });
  }, { passive: false });
  canvas.addEventListener("dblclick", () => {
    if (activeLayout === "desktop" && !gameMode && modalState.status === "running") enterGameMode();
  });

  /* Mobile Safe Left-Zone Swipe-Right Gesture (x in [18px, 140px], avoiding Android edge back) */
  let touchSwipe = null;
  stage.addEventListener("touchstart", (e) => {
    if (activeLayout !== "mobile" || !mobFs || !railHidden || e.touches.length !== 1) return;
    const t = e.touches[0];
    if (t.clientX >= 18 && t.clientX <= 140) {
      touchSwipe = { x0: t.clientX, y0: t.clientY, t0: performance.now() };
    } else {
      touchSwipe = null;
    }
  }, { passive: true });
  stage.addEventListener("touchmove", (e) => {
    if (!touchSwipe || e.touches.length !== 1) return;
    const t = e.touches[0];
    const dx = t.clientX - touchSwipe.x0;
    const dy = Math.abs(t.clientY - touchSwipe.y0);
    if (dx >= 45 && dy < 38 && performance.now() - touchSwipe.t0 < 600) {
      touchSwipe = null;
      summonRail();
    }
  }, { passive: true });
  stage.addEventListener("touchend", () => { touchSwipe = null; }, { passive: true });

  let edgeSwipe = null;
  edgeHandle.addEventListener("touchstart", (e) => {
    if (e.touches.length === 1) edgeSwipe = { x0: e.touches[0].clientX };
  }, { passive: true });
  edgeHandle.addEventListener("touchmove", (e) => {
    if (!edgeSwipe || e.touches.length !== 1) return;
    if (e.touches[0].clientX - edgeSwipe.x0 >= 18) {
      edgeSwipe = null;
      summonRail();
    }
  }, { passive: true });
  edgeHandle.addEventListener("click", (e) => {
    e.stopPropagation();
    summonRail();
  });
  mobRail.addEventListener("pointerdown", () => resetRailAutoHide(), { passive: true });

  const heldKeys = new Set();
  function isBrowserShortcut(e) {
    if (gameMode) return e.code === "F12";
    if (e.code === "F5" || e.code === "F11" || e.code === "F12") return true;
    return e.ctrlKey && ["r", "l", "t", "w", "n", "d"].includes(e.key.toLowerCase());
  }

  function shouldCaptureKeyboard() {
    if (!ws || ws.readyState !== 1) return false;
    if (offPlay()) return false;
    if (activeLayout === "mobile" && isMobileUiFocused()) return false;
    if (gameMode || document.activeElement === canvas) return true;
    return false;
  }

  window.addEventListener("keydown", (e) => {
    if (e.code === "Escape" && offPlay()) {
      e.preventDefault();
      showView("play");
      return;
    }
    if (gameMode && e.code === "Escape" && e.shiftKey) {
      e.preventDefault(); e.stopPropagation();
      exitGameMode();
      return;
    }
    if (activeLayout === "mobile" && isMobileUiFocused() && handleMobileKeyboardNav(e)) {
      return;
    }
    if (!shouldCaptureKeyboard() || isBrowserShortcut(e)) return;
    const k = xkey(e.code, e.key);
    if (!k) return;
    e.preventDefault(); e.stopPropagation();
    if (!e.repeat) { heldKeys.add(k); sendInput({ t: "kd", k }); }
  }, { capture: true });

  window.addEventListener("keyup", (e) => {
    const k = xkey(e.code, e.key);
    if (!k || !heldKeys.has(k)) return;
    e.preventDefault(); e.stopPropagation();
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
    else fetchModalStatus(false);
  });

  /* ---------------- Mobile Controller & Keyboard UI Navigation ---------------- */
  function focusableItems() {
    if (activeLayout !== "mobile") return [];
    const root = mobTab !== "none" ? mobDrawer : (isMobileRailVisible() ? mobRail : stageOverlay);
    if (!root || root.hidden) return [];
    const list = $$("[data-gp-item]:not(:disabled)", root).filter((el) => !el.hidden && el.offsetParent !== null);
    if (mobTab !== "none") {
      return list.concat($$("[data-gp-item]:not(:disabled)", mobRail).filter((el) => !el.hidden));
    }
    if (root === mobRail && !stageOverlay.hidden && !stageOrb.disabled) {
      return list.concat([stageOrb]);
    }
    return list;
  }

  function clearGpFocus() {
    $$("[data-gp-item].gp-focus").forEach((el) => el.classList.remove("gp-focus"));
  }

  function applyGpFocus() {
    clearGpFocus();
    if (activeLayout !== "mobile" || !isMobileUiFocused()) return;
    const items = focusableItems();
    if (!items.length) return;
    if (gpFocusIdx >= items.length) gpFocusIdx = 0;
    if (gpFocusIdx < 0) gpFocusIdx = items.length - 1;
    items[gpFocusIdx].classList.add("gp-focus");
    items[gpFocusIdx].scrollIntoView({ block: "nearest" });
  }

  function moveGpFocus(delta) {
    const items = focusableItems();
    if (!items.length) return;
    gpFocusIdx = (gpFocusIdx + delta + items.length) % items.length;
    applyGpFocus();
    resetRailAutoHide();
  }

  function stepFocusedSeg(dir) {
    const cur = document.querySelector("[data-gp-item].gp-focus");
    const seg = cur && cur.closest(".seg[data-seg]");
    if (!seg) return false;
    const btns = $$("button[data-val]", seg);
    const idx = btns.indexOf(cur);
    if (idx < 0) return false;
    const nextBtn = btns[(idx + dir + btns.length) % btns.length];
    if (nextBtn && !nextBtn.disabled) {
      nextBtn.click();
      const items = focusableItems();
      const ni = items.indexOf(nextBtn);
      if (ni >= 0) gpFocusIdx = ni;
      applyGpFocus();
    }
    return true;
  }

  function cycleMobTab(dir) {
    const tabs = ["none", "power", "video", "info"];
    const next = tabs[(tabs.indexOf(mobTab) + dir + tabs.length) % tabs.length];
    mobTab = next;
    if (mobFs && !railSummoned && railHidden) summonRail();
    updateMobDrawerVisibility();
    gpFocusIdx = 0;
    applyGpFocus();
    resetRailAutoHide();
  }

  function handleMobileKeyboardNav(e) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); moveGpFocus(e.key === "ArrowDown" ? 1 : -1); return true;
    }
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      const dir = e.key === "ArrowRight" ? 1 : -1;
      if (!stepFocusedSeg(dir)) moveGpFocus(dir);
      return true;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      const cur = document.querySelector("[data-gp-item].gp-focus") || focusableItems()[0];
      if (cur && !cur.disabled) cur.click();
      return true;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      if (mobTab !== "none") setMobTab("none");
      else if (mobFs && railSummoned) hideRail();
      return true;
    }
    if (e.key.toLowerCase() === "q" || e.key.toLowerCase() === "e") {
      e.preventDefault(); cycleMobTab(e.key.toLowerCase() === "e" ? 1 : -1); return true;
    }
    return false;
  }

  /* ---------------- 125 Hz Gamepad + Chord + UI Navigation ---------------- */
  const GP_BTN_BITS = [
    [0, 0x1000], [1, 0x2000], [2, 0x4000], [3, 0x8000],
    [4, 0x0100], [5, 0x0200], [8, 0x0020], [9, 0x0010],
    [10, 0x0040], [11, 0x0080], [12, 0x0001], [13, 0x0002],
    [14, 0x0004], [15, 0x0008], [16, 0x0400],
  ];
  const gpActive = new Map();
  let gpPollTimer = null;
  let lastGpUiT = 0;
  let prevNavBtns = 0;
  let lastNavMoveAt = 0;
  let chordStartMs = 0;
  let chordTriggered = false;

  function clampU8(v) { return Math.max(0, Math.min(255, Math.round((v || 0) * 255))); }
  function clampI16(v) { return Math.max(-32768, Math.min(32767, Math.round((v || 0) * 32767))); }

  function updateGpLabel() {
    if (!gpActive.size) {
      gpStateEl.textContent = "Controller: none (press any button)";
      gpSummary.textContent = "none";
      return;
    }
    const names = [];
    for (const [slot, info] of gpActive) {
      names.push(`#${slot + 1}: ${info.id.slice(0, 28)} ${info.stat} tx=${info.tx}`);
    }
    gpStateEl.textContent = "Controller " + names.join(" | ");
    gpSummary.textContent = [...gpActive.values()][0].id.replace(/\s*\(.*$/, "").slice(0, 22) || "connected";
  }

  function ensureGpTimer() {
    if (gpActive.size && !gpPollTimer) gpPollTimer = setInterval(() => pollGamepads(false), 8);
    else if (!gpActive.size && gpPollTimer) { clearInterval(gpPollTimer); gpPollTimer = null; }
  }

  function driveMobileControllerUi(buttons, lxNorm, lyNorm, now) {
    const rising = buttons & ~prevNavBtns;
    prevNavBtns = buttons;

    if (rising & 0x1000) { // A
      const cur = document.querySelector("[data-gp-item].gp-focus") || focusableItems()[0];
      if (cur && !cur.disabled) cur.click();
    } else if (rising & 0x2000) { // B
      if (mobTab !== "none") setMobTab("none");
      else if (mobFs && railSummoned) hideRail();
    } else if (rising & 0x0100) { // LB
      cycleMobTab(-1);
    } else if (rising & 0x0200) { // RB
      cycleMobTab(1);
    }

    let dirV = 0, dirH = 0;
    if ((buttons & 0x0001) || lyNorm < -0.55) dirV = -1;
    else if ((buttons & 0x0002) || lyNorm > 0.55) dirV = 1;
    if ((buttons & 0x0004) || lxNorm < -0.55) dirH = -1;
    else if ((buttons & 0x0008) || lxNorm > 0.55) dirH = 1;

    const dpadRising = rising & 0x000F;
    if ((dirV || dirH) && (dpadRising || now - lastNavMoveAt >= 220)) {
      lastNavMoveAt = now;
      if (dirV) moveGpFocus(dirV);
      else if (dirH && !stepFocusedSeg(dirH)) moveGpFocus(dirH);
    }
  }

  function pollGamepads(force) {
    const pads = navigator.getGamepads ? navigator.getGamepads() : [];
    const now = performance.now();
    const seen = new Set();
    let uiChanged = false;
    let primaryBtns = 0, primaryLx = 0, primaryLy = 0, hasPrimary = false;

    const uiNavMode = (activeLayout === "mobile") && isMobileUiFocused();

    for (let i = 0; i < pads.length; i++) {
      const gp = pads[i];
      if (!gp || !gp.connected || i >= 4) continue;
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
      const dz = (v) => Math.abs(v || 0) < 0.08 ? 0 : v;
      const ax0 = dz(gp.axes[0]), ax1 = dz(gp.axes[1]);
      const lx = clampI16(ax0), ly = clampI16(-ax1);
      const rx = clampI16(dz(gp.axes[2])), ry = clampI16(-dz(gp.axes[3]));

      if (!hasPrimary) {
        hasPrimary = true;
        primaryBtns = buttons;
        primaryLx = gp.axes[0] || 0;
        primaryLy = gp.axes[1] || 0;
      }

      const outKey = uiNavMode ? "0,0,0,0,0,0,0" : `${buttons},${lt},${rt},${lx},${ly},${rx},${ry}`;
      const isNew = !prev;
      if (isNew || (force && (!prev.infoSent || (ws && ws.readyState === 1)))) {
        sendInput({
          t: "gpinfo", i, id: gp.id || "Gamepad",
          map: gp.mapping || "raw", nb: gp.buttons ? gp.buttons.length : 0, na: gp.axes ? gp.axes.length : 0,
        });
      }

      let tx = prev ? prev.tx : 0;
      let lastSent = prev ? prev.lastSent : 0;
      if (force || isNew || prev.key !== outKey || (now - prev.lastSent >= 1000)) {
        if (uiNavMode) sendInput({ t: "gp", i, c: 1, b: 0, lt: 0, rt: 0, lx: 0, ly: 0, rx: 0, ry: 0 });
        else sendInput({ t: "gp", i, c: 1, b: buttons, lt, rt, lx, ly, rx, ry });
        tx++;
        lastSent = now;
      }
      const stat = `b=0x${buttons.toString(16)} L=(${lx},${ly}) R=(${rx},${ry})`;
      gpActive.set(i, { key: outKey, id: gp.id || "Gamepad", stat, tx, lastSent, infoSent: true });
      if (isNew || prev.key !== outKey) uiChanged = true;
    }

    /* SteamOS-style Select+Start chord (0x0020 | 0x0010) held 350 ms toggles mobile rail */
    if (hasPrimary && (primaryBtns & 0x0030) === 0x0030) {
      if (!chordStartMs) chordStartMs = now;
      if (!chordTriggered && now - chordStartMs >= 350) {
        chordTriggered = true;
        if (activeLayout === "mobile") {
          if (mobFs && !railSummoned && railHidden) {
            summonRail();
            toast("Menu opened");
          } else if (mobFs) {
            hideRail();
            toast("Back to game");
          }
        }
      }
    } else {
      chordStartMs = 0;
      chordTriggered = false;
    }

    if (hasPrimary && uiNavMode) {
      driveMobileControllerUi(primaryBtns, primaryLx, primaryLy, now);
    } else {
      prevNavBtns = 0;
    }

    for (const slot of Array.from(gpActive.keys())) {
      if (!seen.has(slot)) {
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
    if (e.gamepad && e.gamepad.index < 4) {
      const prev = gpActive.get(e.gamepad.index);
      if (prev && !prev.missingSince) prev.missingSince = performance.now();
    }
    pollGamepads(false);
  });
  window.addEventListener("pagehide", () => { releaseGamepads(); gpActive.clear(); });
  setInterval(() => pollGamepads(false), 1000);

  /* ---------------- UI Event Delegation ---------------- */
  document.addEventListener("click", async (e) => {
    const segBtn = e.target.closest(".seg[data-seg] button[data-val]");
    if (segBtn) {
      const segName = segBtn.closest(".seg").dataset.seg;
      const val = segBtn.dataset.val;
      if (segName === "layoutPref") {
        layoutPref = val;
        localStorage.setItem("ms_layout_mode", val);
        applyLayout(true);
        toast("Layout: " + segBtn.textContent);
        return;
      }
      cfg[segName] = val;
      updateSettingLabels();
      if (segName !== "dispres") {
        sendCfg();
        toast(`${segName[0].toUpperCase() + segName.slice(1)} → ${segBtn.textContent}`);
      }
      resetRailAutoHide();
      return;
    }

    const actEl = e.target.closest("[data-act]");
    if (!actEl || actEl.disabled) return;
    const act = actEl.dataset.act;

    if (act === "start" || act === "stop") {
      await triggerContainer(act);
    } else if (act === "gaming-check") {
      try {
        const r = await fetch("/api/modal/gaming/check", { method: "POST" });
        const j = await r.json().catch(() => ({}));
        if (j.state) modalState = j.state;
        startAfterProbe = modalState.status === "probing";
        renderModalUi();
        scheduleNextStatusPoll();
      } catch (_) {
        toast("GPU check failed", true);
      }
    } else if (act === "refresh") {
      actEl.classList.add("spin");
      await fetchModalStatus(true);
      setTimeout(() => actEl.classList.remove("spin"), 550);
    } else if (act === "gamemode") {
      if (gameMode) exitGameMode();
      else enterGameMode();
    } else if (act === "toggleview") {
      if (curSource === "headless") {
        if (locked()) document.exitPointerLock();
        sendInput({ t: "view", mode: "x11" });
      } else {
        sendInput({ t: "view", mode: "headless" });
      }
      resetRailAutoHide();
    } else if (act === "reconnect") {
      if (modalState.ws_url) {
        reconnDelay = 800;
        connectStream(modalState.ws_url);
        toast("Reconnecting stream…");
      }
    } else if (act === "nav" || act === "mob-page") {
      if (act === "mob-page" && mobTab !== "none") setMobTab("none");
      showView(actEl.dataset.val || "play");
    } else if (act === "mob-play") {
      if (mobFs && railSummoned) hideRail();
      else enterMobilePlay();
    } else if (act === "mob-exitfs") {
      exitMobileFullscreen();
    } else if (act === "mob-tab") {
      setMobTab(actEl.dataset.val || "none");
    } else if (act === "dismiss-insecure") {
      dismissInsecureOverlay = true;
      renderStageOverlay();
    } else if (act === "copyssh") {
      if (modalState.ssh_cmd && navigator.clipboard) {
        navigator.clipboard.writeText(modalState.ssh_cmd).then(() => toast("SSH command copied")).catch(() => {});
      }
    } else if (act === "applyres") {
      const mode = cfg.dispres === "1080" ? "1080p" : "720p";
      if (!confirm(`Switch container display & DRG resolution to ${mode}? This restarts Steam/game (~5 s).`)) return;
      actEl.disabled = true;
      actEl.textContent = "Applying…";
      try {
        const r = await fetch("/api/modal/proxy/display", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) throw new Error(j.error || ("HTTP " + r.status));
        streamInfo = `display ${j.w}x${j.h}`;
        toast(`Display set to ${j.w}x${j.h}`);
      } catch (err) {
        toast("Display change failed: " + (err && err.message || err), true);
      } finally {
        actEl.disabled = false;
        actEl.textContent = "Apply";
      }
    } else if (act === "logout") {
      await fetch("/api/logout", { method: "POST" }).catch(() => {});
      location.href = "/login" + location.hash;
    } else if (act === "steam-switch") {
      try {
        const r = await fetch("/api/steam/switch", { method: "POST" });
        if (r.status === 401) { location.href = "/login" + location.hash; return; }
        if (!r.ok) throw new Error("HTTP " + r.status);
        toast("Restarting Steam at account picker…");
      } catch (_) {
        toast("Failed to switch Steam account", true);
      }
      resetRailAutoHide();
    } else if (act === "steam-logout") {
      if (!confirm("Sign out all remembered Steam accounts? Installed games stay intact.")) return;
      try {
        const r = await fetch("/api/steam/logout", { method: "POST" });
        if (r.status === 401) { location.href = "/login" + location.hash; return; }
        if (!r.ok) throw new Error("HTTP " + r.status);
        toast("Signed out Steam — restarting at login…");
      } catch (_) {
        toast("Failed to sign out Steam", true);
      }
      resetRailAutoHide();
    } else if (act === "painter") {
      const want = !painterEnabled;
      try {
        const r = await fetch("/api/modal/proxy/painter", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled: want }),
        });
        const j = await r.json().catch(() => ({}));
        painterEnabled = Boolean(j.enabled);
        $("#painterSwitch").setAttribute("aria-checked", String(painterEnabled));
        toast(`Steam RP mirror ${painterEnabled ? "enabled" : "disabled"}`);
      } catch (_) {
        toast("Failed to toggle Steam RP mirror", true);
      }
      resetRailAutoHide();
    }
  });

  /* ---------------- Boot ---------------- */
  if (["minecraft", "windows"].includes(viewFromUrl()) || detectLayout() === "desktop") showView(viewFromUrl(), false);
  window.addEventListener("popstate", () => showView(viewFromUrl(), false));
  applyLayout(true);
  updateSettingLabels();
  updateGameState();
  updateGpLabel();
  renderModalUi();
  fetchModalStatus(false);
})();
