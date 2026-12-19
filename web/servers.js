/* Minecraft server manager + Windows VPS pages. Loaded after modal.js. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  function toast(msg, isError = false) {
    const t = $("#toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.toggle("error", !!isError);
    t.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => (t.hidden = true), isError ? 4200 : 2600);
  }

  async function api(method, url, body, raw) {
    const opt = { method, cache: "no-store", headers: {} };
    if (raw !== undefined) opt.body = raw;
    else if (body !== undefined) {
      opt.body = JSON.stringify(body);
      opt.headers["Content-Type"] = "application/json";
    }
    const r = await fetch(url, opt);
    if (r.status === 401) {
      location.href = "/login";
      throw new Error("Signed out");
    }
    let j = {};
    try { j = await r.json(); } catch { j = { ok: r.ok }; }
    if (!r.ok || j.ok === false) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }

  async function copy(text, what) {
    try {
      await navigator.clipboard.writeText(text);
      toast(`${what} copied`);
    } catch {
      prompt(`Copy ${what.toLowerCase()}:`, text);
    }
  }

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtSize = (b) => (b > 1 << 30 ? (b / (1 << 30)).toFixed(1) + " GB" : b > 1 << 20 ? (b / (1 << 20)).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
  const fmtTime = (t) => (t ? new Date(t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
  const ago = (t) => {
    const s = Math.max(0, Date.now() / 1000 - t);
    return s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
  };
  let view = "play";

  /* =================================================================== Minecraft */
  const MC_LABEL = {
    stopped: "Stopped", preparing: "Preparing", starting: "Starting", running: "Running",
    stopping: "Stopping", error: "Error",
  };
  const MC_PILL = { preparing: "starting", starting: "starting", running: "running", stopping: "stopping", error: "error" };
  let mcServers = [];
  let mcSel = null; // selected server id, or "new"
  let mcTab = "console";
  let mcLogSeq = 0;
  let mcLogFor = null;
  let mcPollT = null;
  let mcVersionsLoaded = false;

  async function mcLoad() {
    try {
      const j = await api("GET", "/api/mc/servers");
      mcServers = j.servers || [];
      mcRenderList();
      if (mcSel && mcSel !== "new" && !mcServers.find((s) => s.id === mcSel)) mcSel = null;
      if (!mcSel && mcServers.length) mcSelect(mcServers[0].id);
      else mcRenderDetail();
      const running = mcServers.filter((s) => s.state.status !== "stopped").length;
      const c = $("#navMcCount");
      c.hidden = !running;
      c.textContent = running ? `${running} on` : "";
    } catch (e) {
      $("#mcList").innerHTML = `<p class="empty-note">Could not load servers: ${esc(e.message)}</p>`;
    }
  }

  function mcRenderList() {
    const list = $("#mcList");
    if (!mcServers.length) {
      list.innerHTML = `<div class="empty-card"><strong>No servers yet</strong><p>Create a Paper server. It runs on Modal only while you play and stops itself when empty.</p><button type="button" class="btn primary" data-mc-new>New server</button></div>`;
      return;
    }
    list.innerHTML = mcServers.map((s) => {
      const st = s.state.status;
      const players = (s.state.players || []).length;
      return `<button type="button" class="mc-item" data-mc-id="${esc(s.id)}" aria-current="${s.id === mcSel}">
        <span class="mc-item-top"><strong>${esc(s.name)}</strong><span class="status-pill sm" data-state="${MC_PILL[st] || "stopped"}"><span class="dot"></span>${MC_LABEL[st] || st}</span></span>
        <span class="mc-item-sub mono">Paper ${esc(s.state.version && st !== "stopped" ? s.state.version : s.version)} · ${s.ram_mb / 1024} GB · ${st === "running" ? players + " online" : "$" + s.cost_hour.toFixed(2) + "/h"}</span>
      </button>`;
    }).join("");
  }

  function mcCurrent() {
    return mcServers.find((s) => s.id === mcSel) || null;
  }

  function mcSelect(id) {
    if (mcSel !== id) {
      mcLogSeq = 0;
      mcLogFor = null;
      $("#mcConsole").textContent = "";
    }
    mcSel = id;
    if (id === "new") mcSetTab("settings");
    mcRenderList();
    mcRenderDetail(true);
    if (id !== "new" && mcTab === "files") mcLoadFiles();
  }

  function mcSetTab(tab) {
    mcTab = tab;
    $$("#mcTabs [role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
    $$("#mcDetail [data-tab-body]").forEach((b) => (b.hidden = b.dataset.tabBody !== tab));
    if (tab === "files") mcLoadFiles();
    if (tab === "console") mcPollLog();
  }

  function mcRenderDetail(fillForm = false) {
    const box = $("#mcDetail");
    const s = mcCurrent();
    const isNew = mcSel === "new";
    box.hidden = !s && !isNew;
    if (!s && !isNew) return;
    const st = isNew ? "stopped" : s.state.status;
    $("#mcName").textContent = isNew ? "New server" : s.name;
    $("#mcPill").dataset.state = MC_PILL[st] || "stopped";
    $("#mcPillText").textContent = isNew ? "Not created" : (s.state.step && st !== "stopped" && st !== "running" ? s.state.step : MC_LABEL[st] || st);
    $("#mcPill").hidden = isNew;
    $("#mcStartBtn").hidden = isNew;
    $("#mcStopBtn").hidden = isNew;
    $("#mcStartBtn").disabled = st !== "stopped";
    $("#mcStopBtn").disabled = st === "stopped" || st === "stopping";
    $("#mcStopBtn").textContent = st === "stopping" || st === "preparing" ? "Force stop" : "Stop";
    if (st === "stopping" || st === "preparing") $("#mcStopBtn").disabled = false;
    $("#mcTabs").hidden = isNew;
    $("#mcDeleteBtn").hidden = isNew;
    $("#mcCancelBtn").hidden = !isNew;
    $("#mcSaveBtn").textContent = isNew ? "Create server" : "Save";

    // Join address
    const join = $("#mcJoin");
    const j = !isNew && st !== "stopped" ? s.state.join : null;
    const addr = j && (s.address === "playit" ? j.playit || j.modal : j.modal);
    join.hidden = !addr;
    if (addr) {
      const ready = st === "running";
      join.innerHTML = `<div><span class="eyebrow">${s.address === "playit" ? "playit.gg address" : "Join address"}${ready ? "" : " (starting…)"}</span><code class="mono">${esc(addr)}</code></div><button type="button" class="btn sm" data-copy="${esc(addr)}">Copy</button>`;
    }
    if (!isNew) {
      const parts = [`Paper ${s.state.version || s.version}${s.state.build ? " #" + s.state.build : ""}`, `${s.ram_mb / 1024} GB RAM`, `${s.cpu} CPU`, `~$${s.cost_hour.toFixed(2)}/h while on`];
      if (st === "running" && s.state.ready_at) {
        const idle = s.state.idle_min > 0 && !(s.state.players || []).length
          ? ` · stops in ~${Math.max(0, Math.ceil((s.state.idle_min * 60 - (s.state.now - s.state.last_player_at)) / 60))} min if empty` : "";
        parts.push(`up ${ago(s.state.ready_at)}${idle}`);
      }
      if (st === "error" && s.state.error) parts.push(s.state.error);
      $("#mcMeta").textContent = parts.join(" · ");
      const pl = s.state.players || [];
      $("#mcPlayers").textContent = st !== "running" ? "Start the server to use the console." : pl.length ? `Online (${pl.length}${s.state.max_players ? "/" + s.state.max_players : ""}): ${pl.join(", ")}` : "No players online.";
      $("#mcCmd").disabled = st !== "running" && st !== "starting";
    } else {
      $("#mcMeta").textContent = "Pick a version and size. You can change everything later.";
    }
    if (fillForm) mcFillForm(isNew ? null : s);
  }

  function mcFillForm(s) {
    const f = $("#mcForm");
    const d = s || { name: "", version: "latest", ram_mb: 3072, cpu: 2, idle_min: 10, max_hours: 8, address: "modal",
      props: { motd: "A Modal Minecraft server", difficulty: "normal", gamemode: "survival", "max-players": 10, "view-distance": 10, pvp: true, "online-mode": true, "white-list": false } };
    f.name.value = d.name;
    mcEnsureVersion(d.version);
    f.version.value = d.version;
    f.ram_mb.value = String(d.ram_mb);
    f.cpu.value = String(Math.round(d.cpu));
    f.idle_min.value = String(d.idle_min);
    f.max_hours.value = String(d.max_hours);
    $$('input[name="address"]', f).forEach((r) => (r.checked = r.value === (d.address || "modal")));
    f.playit_secret.value = d.playit_secret_set ? "********" : "";
    f.playit_address.value = d.playit_address || "";
    const p = d.props || {};
    $$("[name^='p.']", f).forEach((el) => {
      const k = el.name.slice(2);
      if (el.type === "checkbox") el.checked = !!p[k];
      else el.value = p[k] ?? "";
    });
    mcFormChanged();
  }

  function mcEnsureVersion(v) {
    const sel = $("#mcVersionSel");
    if (v && !$$("option", sel).some((o) => o.value === v)) sel.add(new Option(v, v));
  }

  function mcFormChanged() {
    const f = $("#mcForm");
    const playit = f.querySelector('input[name="address"]:checked')?.value === "playit";
    $$(".playit-only", f).forEach((el) => (el.hidden = !playit));
    const cost = Number(f.cpu.value) * 0.142 + ((Number(f.ram_mb.value) + 1024) / 1024) * 0.024;
    $("#mcCost").textContent = `About $${cost.toFixed(2)} per hour while the server is on. Nothing while it is stopped (only storage).`;
  }

  async function mcLoadVersions() {
    if (mcVersionsLoaded) return;
    try {
      const j = await api("GET", "/api/mc/versions");
      const sel = $("#mcVersionSel");
      const cur = sel.value;
      for (const v of j.versions) if (!$$("option", sel).some((o) => o.value === v)) sel.add(new Option(v, v));
      sel.value = cur;
      mcVersionsLoaded = true;
    } catch (e) {
      /* keep "Latest" only */
    }
  }

  function mcFormData() {
    const f = $("#mcForm");
    const body = {
      name: f.name.value.trim(), version: f.version.value, ram_mb: Number(f.ram_mb.value), cpu: Number(f.cpu.value),
      idle_min: Number(f.idle_min.value), max_hours: Number(f.max_hours.value),
      address: f.querySelector('input[name="address"]:checked')?.value || "modal",
      playit_secret: f.playit_secret.value, playit_address: f.playit_address.value.trim(), props: {},
    };
    $$("[name^='p.']", f).forEach((el) => {
      const k = el.name.slice(2);
      body.props[k] = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value || 0) : el.value;
    });
    return body;
  }

  async function mcPollLog() {
    const s = mcCurrent();
    if (!s || mcTab !== "console" || view !== "minecraft") return;
    if (s.state.status === "stopped") return;
    if (mcLogFor !== s.id) {
      mcLogFor = s.id;
      mcLogSeq = 0;
      $("#mcConsole").textContent = "";
    }
    try {
      const j = await api("GET", `/api/mc/servers/${s.id}/log?since=${mcLogSeq}`);
      if (j.lines && j.lines.length) {
        const pre = $("#mcConsole");
        const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40;
        if (j.seq < mcLogSeq) pre.textContent = ""; // supervisor restarted
        pre.textContent += j.lines.map((l) => l[1]).join("\n") + "\n";
        if (pre.textContent.length > 300000) pre.textContent = pre.textContent.slice(-200000);
        if (atBottom) pre.scrollTop = pre.scrollHeight;
      }
      mcLogSeq = j.seq;
    } catch {
      /* not answering yet */
    }
  }

  async function mcLoadFiles() {
    const s = mcCurrent();
    if (!s) return;
    try {
      const j = await api("GET", `/api/mc/servers/${s.id}/files`);
      const stopped = s.state.status === "stopped";
      $("#mcBackups").innerHTML = j.backups.length ? j.backups.map((b) => `<li>
          <span class="file-name mono">${esc(b.name)}</span><span class="file-meta">${fmtSize(b.size)}</span>
          <a class="btn sm" href="/api/mc/servers/${esc(s.id)}/backups/${encodeURIComponent(b.name)}" download>Download</a>
          <button type="button" class="btn sm" data-mc-restore="${esc(b.name)}" ${stopped ? "" : "disabled title='Stop the server first'"}>Restore</button>
          <button type="button" class="btn sm danger" data-mc-del="backups/${esc(b.name)}" aria-label="Delete backup">✕</button></li>`).join("")
        : `<li class="empty-note">No backups yet.</li>`;
      $("#mcPlugins").innerHTML = j.plugins.length ? j.plugins.map((p) => `<li>
          <span class="file-name mono">${esc(p.name)}</span><span class="file-meta">${fmtSize(p.size)}</span>
          <button type="button" class="btn sm danger" data-mc-del="plugins/${esc(p.name)}" aria-label="Delete plugin">✕</button></li>`).join("")
        : `<li class="empty-note">No plugins. Upload Paper/Bukkit .jar files.</li>`;
    } catch (e) {
      toast(e.message, true);
    }
  }

  function mcSchedule() {
    clearTimeout(mcPollT);
    if (view !== "minecraft" || document.hidden) return;
    const busy = mcServers.some((s) => !["stopped", "running"].includes(s.state.status));
    mcPollT = setTimeout(async () => {
      await mcLoad();
      await mcPollLog();
      mcSchedule();
    }, busy ? 2000 : 4000);
  }

  async function mcAction(fn, okMsg) {
    try {
      await fn();
      if (okMsg) toast(okMsg);
    } catch (e) {
      toast(e.message, true);
    }
    await mcLoad();
    mcSchedule();
  }

  function initMinecraft() {
    $("#viewMinecraft").addEventListener("click", async (e) => {
      const t = e.target.closest("button, a");
      if (!t) return;
      if (t.dataset.mcId) return mcSelect(t.dataset.mcId);
      if (t.hasAttribute("data-mc-new") || t.id === "mcNewBtn") {
        mcLoadVersions();
        return mcSelect("new");
      }
      if (t.dataset.copy) return copy(t.dataset.copy, "Address");
      if (t.dataset.tab) return mcSetTab(t.dataset.tab);
      const s = mcCurrent();
      if (t.id === "mcCancelBtn") {
        mcSel = mcServers[0]?.id || null;
        mcSetTab("console");
        return mcRenderDetail(true);
      }
      if (!s) return;
      if (t.id === "mcStartBtn") {
        t.disabled = true;
        toast("Starting server…");
        return mcAction(() => api("POST", `/api/mc/servers/${s.id}/start`));
      }
      if (t.id === "mcStopBtn") {
        const force = t.textContent.startsWith("Force");
        if (force && !confirm("Force stop ends the server without saving the last minutes. Continue?")) return;
        return mcAction(() => api("POST", `/api/mc/servers/${s.id}/stop`, { force }), force ? "Stopped" : "Saving world and stopping…");
      }
      if (t.id === "mcDeleteBtn") {
        if (!confirm(`Delete "${s.name}" with its world, plugins and backups? This cannot be undone.`)) return;
        mcSel = null;
        return mcAction(() => api("DELETE", `/api/mc/servers/${s.id}`), "Server deleted");
      }
      if (t.id === "mcBackupBtn") {
        await mcAction(() => api("POST", `/api/mc/servers/${s.id}/backup`), "Backup started");
        return setTimeout(mcLoadFiles, 4000);
      }
      if (t.dataset.mcRestore) {
        if (!confirm(`Replace the current world with ${t.dataset.mcRestore}? Make a backup first if you want to keep it.`)) return;
        t.disabled = true;
        await mcAction(() => api("POST", `/api/mc/servers/${s.id}/backups/${encodeURIComponent(t.dataset.mcRestore)}/restore`), "World restored");
        return mcLoadFiles();
      }
      if (t.dataset.mcDel) {
        const [kind, name] = t.dataset.mcDel.split("/");
        if (!confirm(`Delete ${name}?`)) return;
        await mcAction(() => api("DELETE", `/api/mc/servers/${s.id}/${kind}/${encodeURIComponent(name)}`), "Deleted");
        return mcLoadFiles();
      }
    });

    $("#mcForm").addEventListener("change", mcFormChanged);
    $("#mcForm").addEventListener("focusin", (e) => { if (e.target.name === "version") mcLoadVersions(); });
    $("#mcForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = mcFormData();
      if (!body.name) return toast("Give the server a name", true);
      const btn = $("#mcSaveBtn");
      btn.disabled = true;
      try {
        if (mcSel === "new") {
          const j = await api("POST", "/api/mc/servers", body);
          toast("Server created. Press Start.");
          await mcLoad();
          mcSelect(j.id);
          mcSetTab("console");
        } else {
          await api("PATCH", `/api/mc/servers/${mcSel}`, body);
          toast("Saved. Applies at the next start.");
          await mcLoad();
          mcRenderDetail(true);
        }
      } catch (err) {
        toast(err.message, true);
      } finally {
        btn.disabled = false;
      }
    });

    $("#mcCmdForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const s = mcCurrent();
      const cmd = $("#mcCmd").value.trim().replace(/^\//, "");
      if (!s || !cmd) return;
      $("#mcCmd").value = "";
      try {
        await api("POST", `/api/mc/servers/${s.id}/cmd`, { cmd });
        setTimeout(mcPollLog, 300);
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("#mcPluginInput").addEventListener("change", async (e) => {
      const s = mcCurrent();
      const files = Array.from(e.target.files || []);
      e.target.value = "";
      if (!s || !files.length) return;
      for (const f of files) {
        if (f.size > 64 * 1024 * 1024) { toast(`${f.name} is larger than 64 MB`, true); continue; }
        toast(`Uploading ${f.name}…`);
        try {
          await api("PUT", `/api/mc/servers/${s.id}/plugins/${encodeURIComponent(f.name)}`, undefined, f);
        } catch (err) {
          toast(`${f.name}: ${err.message}`, true);
        }
      }
      toast("Upload done. Plugins load at the next start.");
      mcLoadFiles();
    });
  }

  /* =================================================================== Windows VPS */
  const WIN_LABEL = { stopped: "Stopped", starting: "Starting", running: "Running", saving: "Saving disk", error: "Error" };
  let win = null;
  let winSize = localStorage.getItem("mcg_win_size") || "s";
  let winPollT = null;
  let winFrameOn = false;
  let winPwShown = false;

  async function winLoad() {
    try {
      const j = await api("GET", "/api/win/status");
      win = j.state;
      winRender();
    } catch (e) {
      $("#winStatus").textContent = `Could not read Windows state: ${e.message}`;
    }
  }

  function winRender() {
    if (!win) return;
    const st = win.status;
    const busy = st === "starting" || st === "saving";
    $("#winPill").dataset.state = { starting: "starting", running: "running", saving: "stopping", error: "error" }[st] || "stopped";
    $("#winPillText").textContent = WIN_LABEL[st] || st;
    $("#navWinDot").hidden = st === "stopped" || st === "error";
    $("#winStartBtn").disabled = st !== "stopped" && st !== "error";
    $("#winStopBtn").disabled = st === "stopped" || st === "error";
    $("#winStopBtn").textContent = st === "saving" ? "Force stop" : "Stop";

    // Sizes
    const sizes = win.sizes || {};
    $("#winSizes").innerHTML = Object.entries(sizes).map(([k, v]) => `<button type="button" class="size-opt" data-size="${k}" aria-pressed="${k === winSize}" ${st !== "stopped" && st !== "error" ? "disabled" : ""}>
        <strong>${esc(v.label)}</strong><span class="mono">$${v.cost_hour.toFixed(2)}/h</span></button>`).join("");

    // Stage
    const ov = $("#winOverlay");
    const frame = $("#winFrame");
    const showFrame = st === "running" && view === "windows";
    if (showFrame && !winFrameOn) {
      frame.src = "/win/view?embed=1";
      frame.hidden = false;
      winFrameOn = true;
    } else if (!showFrame && winFrameOn) {
      frame.src = "about:blank";
      frame.hidden = true;
      winFrameOn = false;
    }
    ov.hidden = st === "running";
    ov.dataset.state = busy ? "starting" : st === "error" ? "error" : "stopped";
    const orb = $("#winOrb");
    orb.disabled = busy;
    $("#winLabel").textContent = st === "starting" ? (win.step || "Starting") : st === "saving" ? "Saving disk" : st === "error" ? "Windows failed to start" : "Windows is off";
    $("#winSub").textContent = st === "starting" ? "Windows Server 2025 · first start installs the viewer (~30 s)"
      : st === "saving" ? "Saving apps and files for the next start"
      : st === "error" ? (win.error || "Unknown error")
      : `Windows Server 2025 · ${sizes[winSize]?.label || ""} · $${sizes[winSize]?.cost_hour?.toFixed(2) || "?"}/h · click to start`;
    $("#winPopout").hidden = st !== "running";

    // RDP
    const rdp = win.rdp ? `${win.rdp[0]}:${win.rdp[1]}` : null;
    $("#winRdpAddr").textContent = rdp || "—";
    $("#winCopyAddr").disabled = !rdp;
    $("#winRdpFile").hidden = !rdp;

    // Disk
    const fast = $("#winFastSw").getAttribute("aria-checked") === "true";
    const region = (win.region || "eu").toUpperCase();
    $("#winFastHint").textContent = fast ? "Saves memory too · runs in US East · 7 days" : `Apps close on stop · runs in ${region}`;
    let diskText = "No saved disk. The next start is a clean Windows.";
    if (win.disk) {
      diskText = `Saved ${fmtTime(win.disk.saved_at)}.`;
      const memLeft = win.disk.mem_expires ? win.disk.mem_expires - Date.now() / 1000 : 0;
      if (fast && memLeft > 12 * 3600 && win.disk.mem_size === winSize) diskText += ` Open apps are saved too (until ${fmtTime(win.disk.mem_expires - 12 * 3600)}).`;
      else if (fast && memLeft > 12 * 3600) diskText += " Pick the same size as last time to get your open apps back.";
      else diskText += " The next start boots this disk (~10 s).";
    }
    $("#winDiskText").textContent = diskText;
    $("#winResetBtn").disabled = !win.disk || st !== "stopped";
    $$(".session .switch", $("#viewWindows")).forEach((b) => (b.disabled = st !== "stopped" && st !== "error"));

    // Status line
    const parts = [];
    if (st === "running") {
      if (win.where) parts.push(win.where);
      if (win.ready_at) parts.push(`up ${ago(win.ready_at)}`);
      if (win.idle_min > 0 && win.last_active_at) {
        const left = win.idle_min * 60 - (Date.now() / 1000 - win.last_active_at);
        parts.push(left < win.idle_min * 60 - 60 ? `no viewer · stops in ~${Math.max(0, Math.ceil(left / 60))} min` : "viewer connected");
      }
      if (win.max_hours && win.started_at) {
        const left = win.started_at + win.max_hours * 3600 - Date.now() / 1000;
        parts.push(`time limit in ${left > 3600 ? (left / 3600).toFixed(1) + " h" : Math.max(0, Math.round(left / 60)) + " min"}`);
      }
    } else if (st === "error") parts.push(win.error || "error");
    else parts.push(st === "stopped" ? "Off · costs nothing while stopped" : win.step || st);
    $("#winStatus").textContent = parts.join(" · ");
  }

  function winSchedule() {
    clearTimeout(winPollT);
    if (view !== "windows" || document.hidden) return;
    const busy = win && (win.status === "starting" || win.status === "saving");
    winPollT = setTimeout(async () => {
      await winLoad();
      winSchedule();
    }, busy ? 1500 : 5000);
  }

  async function winStart() {
    try {
      $("#winStartBtn").disabled = true;
      const keep = $("#winKeepSw").getAttribute("aria-checked") === "true";
      const fast = $("#winFastSw").getAttribute("aria-checked") === "true";
      const j = await api("POST", "/api/win/start", {
        size: winSize, idle_min: Number($("#winIdle").value), max_hours: Number($("#winMaxH").value),
        keep_disk: keep, fast_resume: fast,
      });
      win = { ...win, ...j.state };
      winRender();
      toast("Starting Windows…");
    } catch (e) {
      toast(e.message, true);
    }
    await winLoad();
    winSchedule();
  }

  function initWindows() {
    $("#winStartBtn").addEventListener("click", winStart);
    $("#winOrb").addEventListener("click", () => {
      if (win && (win.status === "stopped" || win.status === "error")) winStart();
    });
    $("#winStopBtn").addEventListener("click", async () => {
      const force = $("#winStopBtn").textContent.startsWith("Force");
      if (force && !confirm("Force stop ends Windows now. The disk save in progress is lost. Continue?")) return;
      try {
        await api("POST", "/api/win/stop", { force });
        toast(force ? "Stopped" : "Saving and stopping…");
      } catch (e) {
        toast(e.message, true);
      }
      await winLoad();
      winSchedule();
    });
    $("#winSizes").addEventListener("click", (e) => {
      const b = e.target.closest("[data-size]");
      if (!b || b.disabled) return;
      winSize = b.dataset.size;
      localStorage.setItem("mcg_win_size", winSize);
      winRender();
    });
    for (const [id, key] of [["#winKeepSw", "mcg_win_keep"], ["#winFastSw", "mcg_win_fast"]]) {
      const sw = $(id);
      if (localStorage.getItem(key)) sw.setAttribute("aria-checked", String(localStorage.getItem(key) === "1"));
      sw.addEventListener("click", () => {
        const on = sw.getAttribute("aria-checked") !== "true";
        sw.setAttribute("aria-checked", String(on));
        localStorage.setItem(key, on ? "1" : "0");
        winRender();
      });
    }
    for (const [id, key] of [["#winIdle", "mcg_win_idle"], ["#winMaxH", "mcg_win_maxh"]]) {
      const el = $(id);
      if (localStorage.getItem(key)) el.value = localStorage.getItem(key);
      el.addEventListener("change", () => localStorage.setItem(key, el.value));
    }
    $("#winCopyAddr").addEventListener("click", () => win?.rdp && copy(`${win.rdp[0]}:${win.rdp[1]}`, "Address"));
    $("#winCopyPw").addEventListener("click", async () => {
      try {
        const j = await api("GET", "/api/win/creds");
        if (!j.password) return toast("The password is made at the first start", true);
        copy(j.password, "Password");
        if (!winPwShown) {
          $("#winPw").textContent = j.password;
          winPwShown = true;
        }
      } catch (e) {
        toast(e.message, true);
      }
    });
    $("#winPopout").addEventListener("click", () => window.open("/win/view", "_blank", "noopener"));
    $("#winResetBtn").addEventListener("click", async () => {
      if (!confirm("Delete the saved Windows disk? All apps and files on it are lost. The next start is a clean Windows.")) return;
      try {
        await api("POST", "/api/win/reset");
        toast("Saved disk deleted");
      } catch (e) {
        toast(e.message, true);
      }
      winLoad();
    });
  }

  /* =================================================================== view switching */
  document.addEventListener("mcg:view", (e) => {
    view = e.detail;
    if (view === "minecraft") {
      mcLoad().then(() => { mcPollLog(); mcSchedule(); });
    } else clearTimeout(mcPollT);
    if (view === "windows") winLoad().then(winSchedule);
    else {
      clearTimeout(winPollT);
      if (winFrameOn) winRender(); // unloads the viewer (it keeps Windows awake while open)
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    if (view === "minecraft") mcSchedule();
    if (view === "windows") winSchedule();
  });

  initMinecraft();
  initWindows();
  // Sidebar badges on load.
  setTimeout(() => { mcLoad(); winLoad(); }, 800);
})();
