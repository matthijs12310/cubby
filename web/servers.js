/* Home, Minecraft and Windows VPS pages. Loaded after modal.js. */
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
    // keepalive: a settings change still arrives when the page closes right after it.
    const opt = { method, cache: "no-store", headers: {}, keepalive: method === "PATCH" };
    if (raw !== undefined) opt.body = raw;
    else if (body !== undefined) {
      opt.body = JSON.stringify(body);
      opt.headers["Content-Type"] = "application/json";
    }
    const r = await fetch(url, opt);
    if (r.status === 401) {
      location.href = "/login" + location.hash;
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
  let view = "home";

  /* =================================================================== Minecraft */
  const MC_LABEL = {
    stopped: "Stopped", preparing: "Preparing", starting: "Starting", running: "Running",
    stopping: "Stopping", restarting: "Restarting", error: "Error",
  };
  const MC_PRESETS = [
    { id: "small", label: "Small", sub: "about 1-3 players", ram_mb: 2048, cpu_min: 0.5, cpu: 2 },
    { id: "normal", label: "Normal", sub: "about 4-10 players", ram_mb: 3072, cpu_min: 0.5, cpu: 2 },
    { id: "large", label: "Large", sub: "about 10-20 players, or many plugins", ram_mb: 6144, cpu_min: 1, cpu: 4 },
  ];
  let mcPricing = null;
  const usd = (n) => "$" + n.toFixed(2);
  function mcPrice(c) {
    if (!mcPricing) return null;
    const rate = mcPricing[c.mode] || mcPricing.flex;
    const mem = ((c.ram_mb + mcPricing.overhead_mb) / 1024) * rate.gib;
    return { low: c.cpu_min * rate.cpu + mem, high: c.cpu * rate.cpu + mem };
  }
  const mcPriceText = (p) => (usd(p.low) === usd(p.high) ? `${usd(p.low)}/h` : `${usd(p.low)}-${usd(p.high)}/h`);
  const MC_PILL = { restarting: "starting", preparing: "starting", starting: "starting", running: "running", stopping: "stopping", error: "error" };
  let mcServers = [];
  let mcLoaded = false;
  let mcSel = null; // selected server id, or "new"
  let mcTab = "console";
  let mcLogSeq = 0;
  let mcLogFor = null;
  let mcLogBoot = null;
  let mcPollT = null;
  let mcVersionsLoaded = false;

  async function mcLoad() {
    try {
      const j = await api("GET", "/api/mc/servers");
      mcServers = j.servers || [];
      mcLoaded = true;
      mcPricing = j.pricing || null;
      mcRenderList();
      if (mcSel && mcSel !== "new" && !mcServers.find((s) => s.id === mcSel)) mcSel = null;
      if (!mcSel && mcServers.length) {
        if (!mcOpenFromUrl()) mcSelect((mcServers.find((x) => !x.draft) || mcServers[0]).id);
      }
      else mcRenderDetail();
      const running = mcServers.filter((s) => s.state.status !== "stopped").length;
      const c = $("#navMcCount");
      c.hidden = !running;
      c.textContent = running ? `${running} on` : "";
    } catch (e) {
      $("#mcList").innerHTML = `<p class="empty-note">Could not load servers: ${esc(e.message)}</p>`;
      if (!mcLoaded) $("#homeList").innerHTML = $("#mcList").innerHTML;
    }
    homeRender();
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
      return `<button type="button" class="mc-item" data-mc-id="${esc(s.id)}" aria-current="${s.draft ? mcSel === "new" && wiz.draft?.id === s.id : s.id === mcSel}">
        <span class="mc-item-top"><strong>${esc(s.name)}</strong><span class="status-pill sm" data-state="${MC_PILL[st] || "stopped"}"><span class="dot"></span>${s.draft ? "Not finished" : MC_LABEL[st] || st}</span></span>
        <span class="mc-item-sub mono">Paper ${esc(s.state.version && st !== "stopped" ? s.state.version : s.version)} · ${s.ram_mb / 1024} GB · ${st === "running" ? players + " online" : mcPriceText(s.cost_hour)}</span>
      </button>`;
    }).join("");
  }

  function mcCurrent() {
    return mcServers.find((s) => s.id === mcSel) || null;
  }

  // Server and tab in the address (#minecraft/my-server/settings), so a refresh keeps them.
  function mcSyncUrl() {
    if (view !== "minecraft") return;
    const sid = mcSel && mcSel !== "new" ? `/${mcSel}${mcTab === "console" ? "" : `/${mcTab}`}` : "";
    history.replaceState(null, "", `#minecraft${sid}`);
  }

  // Opens the server and tab from the address. False when the address names no known server.
  function mcOpenFromUrl() {
    const [page, sid, tab] = location.hash.split("/");
    if (page !== "#minecraft" || !mcServers.some((s) => s.id === sid && !s.draft)) return false;
    mcTab = ["settings", "files", "players"].includes(tab) ? tab : "console";
    mcSelect(sid);
    mcSetTab(mcTab);
    return true;
  }

  /* Auto-save: every change to an existing server is saved by itself. */
  let mcDirty = null; // id of the server with changes that are not sent yet
  let mcSaveT = null;
  let mcSaveQueue = Promise.resolve();

  function mcSaveNote(text, kind = "") {
    const n = $("#mcSaveNote");
    n.textContent = text;
    n.dataset.kind = kind;
    n.hidden = !text;
    clearTimeout(mcSaveNote._t);
    if (kind === "ok") mcSaveNote._t = setTimeout(() => (n.hidden = true), 3500);
  }

  function mcQueueSave(delay) {
    if (!mcSel || mcSel === "new") return;
    mcDirty = mcSel;
    mcSaveNote("Saving…");
    clearTimeout(mcSaveT);
    mcSaveT = setTimeout(mcFlushSave, delay);
  }

  function mcFlushSave() {
    clearTimeout(mcSaveT);
    if (!mcDirty) return mcSaveQueue;
    const sid = mcDirty;
    const body = mcFormData();
    if (!body.name) {
      mcSaveNote("Not saved: give the server a name", "bad");
      return mcSaveQueue;
    }
    mcDirty = null;
    mcSaveQueue = mcSaveQueue.then(async () => {
      try {
        const j = await api("PATCH", `/api/mc/servers/${sid}`, body);
        const i = mcServers.findIndex((s) => s.id === sid);
        if (i >= 0) {
          mcServers[i] = { ...mcServers[i], ...j.server };
          mcRenderList();
          if (mcSel === sid) {
            mcRenderDetail();
            if (body.playit_secret) { // a key typed in by hand is saved: look for its tunnel
              $("#mcForm").playit_secret.value = "";
              mcPlayitDo("check", mcServers[i]);
            }
          }
        }
        if (!mcDirty) mcSaveNote(i >= 0 && mcServers[i].state.status !== "stopped" ? "Saved · applies at the next start" : "Saved", "ok");
      } catch (e) {
        if (!mcDirty) mcDirty = mcSel === sid ? sid : null; // try again with the next change
        mcSaveNote(`Not saved: ${e.message}`, "bad");
      }
    });
    return mcSaveQueue;
  }

  function mcSelect(id) {
    if (mcSel !== id) {
      mcFlushSave(); // reads the form of the old server first
      mcDirty = null;
      mcSaveNote("");
    }
    if (mcSel !== id) {
      mcLogSeq = 0;
      mcLogFor = null;
      mcLogBoot = null;
      $("#mcConsole").textContent = "";
    }
    const wasNew = mcSel === "new";
    const draft = mcServers.find((s) => s.id === id && s.draft);
    if (draft && wasNew && wiz.draft?.id === id) return; // already open
    if (draft) {
      if (wiz.draft?.id !== id) wiz = wizStart(draft);
      id = "new";
    } else if (id === "new") wiz = wizStart();
    mcSel = id;
    if (id !== "new" && wasNew) mcSetTab(mcTab);
    mcRenderList();
    mcRenderDetail(true);
    if (id !== "new" && mcTab === "files") mcLoadFiles();
    if (id !== "new" && mcTab === "players") mcLoadPlayers(true);
    mcSyncUrl();
  }

  function mcSetTab(tab) {
    mcTab = tab;
    $$("#mcTabs [role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
    $$("#mcDetail [data-tab-body]").forEach((b) => (b.hidden = b.dataset.tabBody !== tab));
    if (tab === "files") mcLoadFiles();
    if (tab === "players") mcLoadPlayers(true);
    if (tab === "console") mcPollLog();
    if (tab === "settings") mcPlayitPoll(0);
    mcSyncUrl();
  }

  const mcKilled = new Set(); // servers that did not answer Stop and were ended by force (until the next start)

  function mcStopText(state) {
    if (state.killed) return "The server did not answer, so it was ended by force. The last minutes may be lost. Closing now.";
    if (!state.stop_at) return "Stopping: the server closes and the files are saved.";
    const secs = Math.max(0, Math.round(state.now - state.stop_at));
    return `Stopping: the world is saved and the server closes (${secs} s). This usually takes less than 30 s. If the server does not answer, it is ended by itself after ${state.stop_limit} s.`;
  }

  const mcBusy = (st) => ["stopping", "preparing", "restarting"].includes(st);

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
    $("#mcStopBtn").textContent = mcBusy(st) ? "Force stop" : "Stop";
    if (mcBusy(st)) $("#mcStopBtn").disabled = false;
    $("#mcTabs").hidden = isNew;
    $("#mcWiz").hidden = !isNew;
    if (isNew) $$("#mcDetail [data-tab-body]").forEach((b) => (b.hidden = true));
    mcTodoRender(s);

    // Join address
    const join = $("#mcJoin");
    const j = !isNew && st !== "stopped" && st !== "stopping" ? s.state.join : null;
    const addr = j && (j[s.address] || j.modal);
    const via = !addr ? "" : addr === j.playit ? "playit.gg address" : addr === j.minekube ? "Minekube address" : "Join address";
    join.hidden = !addr;
    if (addr) {
      const ready = st === "running";
      join.innerHTML = `<div><span class="eyebrow">${via}${ready ? "" : " (starting…)"}</span><code class="mono">${esc(addr)}</code></div><button type="button" class="btn sm" data-copy="${esc(addr)}">Copy</button>`;
      if (!s.playit_secret_set && s.address === "modal") join.innerHTML += '<button type="button" class="btn sm" data-fixed-address>Get a fixed address</button>';
    }
    // Modal moved the server: say that it was not a crash.
    const moved = isNew ? null : s.state.moved;
    if (!isNew && s.state.killed) mcKilled.add(s.id);
    else if (!isNew && ["preparing", "starting", "running"].includes(st)) mcKilled.delete(s.id);
    const stopText = isNew ? "" : st === "stopping" ? mcStopText(s.state)
      : st === "stopped" && mcKilled.has(s.id) ? "The server did not answer Stop and was ended by force. The last minutes may be lost." : s.state.address_problem || "";
    $("#mcNotice").hidden = !moved && !stopText;
    if (stopText) $("#mcNotice").textContent = stopText;
    if (moved && !stopText) {
      const saved = moved.saved ? "The world was saved." : "The last minutes may be lost.";
      const same = s.address !== "modal" ? "The join address stays the same." : "The join address is new.";
      $("#mcNotice").textContent = moved.now
        ? "Modal needs this machine, so the server moves to another one. This is not a crash. The world is saved first, and the server starts again by itself in 1-2 minutes."
        : `Modal moved this server to another machine on ${fmtTime(moved.at)}. This was not a crash. ${saved} ${same}`;
    }
    if (!isNew) {
      const parts = [`Paper ${s.state.version || s.version}${s.state.build ? " #" + s.state.build : ""}`, `${s.ram_mb / 1024} GB RAM`, `max ${s.cpu} CPU`, `${mcPriceText(s.cost_hour)} while on`];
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
      $("#mcMeta").textContent = "You can change everything later in the settings.";
    }
    mcWakeRender(s);
    mcGateRender(s);
    if (fillForm) isNew ? wizRender() : mcFillForm(s);
  }

  /* ---- "New server": four short steps. Everything else gets a good default. */
  const WIZ_ADDRESSES = [
    { id: "playit", name: "playit.gg", tag: "Recommended", url: "your-name.gl.joinmc.link",
      facts: ["URL stays the same", "Account required (free)", "Low latency"] },
    { id: "minekube", name: "Minekube", url: "my-server.play.minekube.net",
      facts: ["URL stays the same", "No account required", "Low latency"], whitelist: true },
    { id: "modal", name: "Modal tunnel", tag: "Not recommended", url: "r491.modal.host:33365",
      facts: ["URL changes on every start", "No account required", "Higher latency"] },
  ];
  const WIZ_STARTERS = [
    { id: "link", name: "Friends link", sub: "A web page where friends press Start and see the address." },
    { id: "railway", name: "Join to start", sub: "Friends join one address in Minecraft and the server starts. Needs a free Railway account." },
    { id: "me", name: "Only me", sub: "You press Start in this dashboard." },
  ];
  // playit, Railway and a world need a server that exists. So it is made as a "draft" when one of them is used.
  const wizStart = (d) => ({
    step: 1, name: "", size: "normal", mode: "flex", world: "new", file: null, address: "modal", minekube: "", whitelist: true,
    starter: "link", gate: "", playit: { step: "" }, busy: false, draft: null,
    ...(d && {
      draft: d, name: d.name, mode: d.mode, size: MC_PRESETS.find((p) => p.ram_mb === d.ram_mb)?.id || "normal",
      address: d.draft === "playit" ? "playit" : d.address, minekube: d.minekube_name || "",
      whitelist: d.address !== "minekube" || !!d.props["white-list"], starter: d.gate_token ? "railway" : "link", gate: d.gate_address || "",
    }),
  });
  let wiz = wizStart();

  function wizRender() {
    const w = wiz;
    const size = MC_PRESETS.find((p) => p.id === w.size);
    const price = (p) => { const x = mcPrice({ ...p, mode: w.mode }); return x ? mcPriceText(x) : ""; };
    const card = (group, id, on, html) => `<label class="wiz-card"><input type="radio" name="${group}" value="${id}" ${on ? "checked" : ""}><span>${html}</span></label>`;
    const field = (label, attrs) => `<label class="fld"><span>${label}</span><input autocomplete="off" spellcheck="false" ${attrs}></label>`;
    const tip = `<span class="tip"><button type="button" class="tip-btn" aria-label="Why a whitelist?">?</button><span class="tip-box" role="note">Minekube can show your server in its public server list, so strangers can find it. With a whitelist only players you add can join. Players who are not on it get no message: they end up in the Minekube lobby. <a href="https://connect.minekube.com/guide/advertising#browser-hub" target="_blank" rel="noopener">More on their site</a></span></span>`;
    const steps = {
      1: () => ["Name and size", `
        <label class="fld"><span>Name</span><input name="name" maxlength="40" value="${esc(w.name)}" placeholder="My server"></label>
        <div class="size-row" role="radiogroup" aria-label="Size">${MC_PRESETS.map((p) => card("size", p.id, p.id === w.size,
          `<b>${p.label}</b><small>${p.sub} (estimate)</small><small class="mono">${p.ram_mb / 1024} GB · ${price(p)}</small>`)).join("")}</div>
        <div class="wiz-list" role="radiogroup" aria-label="Type">
          ${card("mode", "flex", w.mode === "flex", "<b>Cheap</b><small>Modal can move the server to another machine (rare). It saves first and is back in 1-2 minutes.</small>")}
          ${card("mode", "steady", w.mode === "steady", "<b>Never interrupted</b><small>3x the price.</small>")}</div>
        <div class="wiz-list" role="radiogroup" aria-label="World">
          ${card("world", "new", w.world === "new", "<b>New world</b>")}
          ${card("world", "import", w.world === "import", "<b>Import a world</b><small>A Java world as .zip: a singleplayer save folder or a server world.</small>")}</div>
        ${w.world === "import" ? `<div class="row"><label class="btn sm">Choose .zip<input type="file" name="file" accept=".zip,application/zip" hidden></label><span>${w.file ? `${esc(w.file.name)} (${fmtSize(w.file.size)})` : "No file chosen"}</span></div>` : ""}`],
      2: () => ["How friends join", `
        <div class="wiz-list" role="radiogroup" aria-label="Join address">${WIZ_ADDRESSES.map((a) => card("address", a.id, a.id === w.address,
          `<b>${a.name}</b>${a.tag ? ` <em class="${a.id}">${a.tag}</em>` : ""}<small class="mono">${a.url}</small><small>${a.facts.join(" · ")}${a.whitelist ? ` · Whitelist recommended ${tip}` : ""}</small>`)).join("")}</div>
        ${w.address === "modal" ? '<p class="hint">This works right away. For friends who come back often, playit.gg or Minekube is better: the address never changes.</p>' : ""}
        ${w.address === "playit" ? `<div class="playit-box" role="status">${mcPlayitHtml(w.draft || {}, w.playit)}</div>` : ""}
        ${w.address === "minekube" ? `<label class="fld"><span>Name in the address (4-16 letters, numbers and dashes)</span><input name="minekube" maxlength="16" value="${esc(w.minekube)}" spellcheck="false"></label>
          <label class="wiz-check"><input type="checkbox" name="whitelist" ${w.whitelist ? "checked" : ""}> Turn the whitelist on</label>
          ${w.whitelist ? "" : `<p class="wiz-warn">Random people can join your server. ${tip}</p>`}` : ""}`],
      3: () => ["Who can start it", `
        <div class="wiz-list" role="radiogroup" aria-label="Who can start it">${WIZ_STARTERS.map((x) => card("starter", x.id, x.id === w.starter, `<b>${x.name}</b><small>${x.sub}</small>`)).join("")}</div>
        ${w.starter !== "railway" ? "" : `<div class="playit-box">${w.draft?.gate_token ? `${mcRailwayHtml(w.draft)}
          ${field("Address from Railway", `name="gate" value="${esc(w.gate)}" placeholder="name.proxy.rlwy.net:12345"`)}`
          : `<p>${w.gateError ? esc(w.gateError) : "Preparing…"}</p>${w.gateError ? '<button type="button" class="btn sm" data-wiz="gate">Try again</button>' : ""}`}</div>`}`],
      4: () => ["Check and create", `<dl class="wiz-sum">
        <dt>Name</dt><dd>${esc(w.name)}</dd>
        <dt>Size</dt><dd>${size.label}, ${size.sub}, ${size.ram_mb / 1024} GB</dd>
        <dt>Type</dt><dd>${w.mode === "flex" ? "Cheap" : "Never interrupted"}</dd>
        <dt>World</dt><dd>${w.world === "import" ? esc(w.file.name) : "New world"}</dd>
        <dt>Address</dt><dd>${w.address === "playit" ? esc(w.draft.playit_address) : w.address === "minekube" ? `${esc(w.minekube)}.play.minekube.net${w.whitelist ? ", whitelist on" : ""}` : WIZ_ADDRESSES.find((a) => a.id === w.address).name}</dd>
        <dt>Started by</dt><dd>${WIZ_STARTERS.find((x) => x.id === w.starter).name}</dd>
        <dt>Price</dt><dd>${price(size)} while it is on. It stops by itself after 10 minutes without players.</dd></dl>`],
    };
    const [title, body] = steps[w.step]();
    const b = (act, label, cls = "") => `<button type="button" class="btn ${cls}" data-wiz="${act}">${label}</button>`;
    $("#mcWiz").innerHTML = `<p class="wiz-step">Step ${w.step} of 4 · <b>${title}</b></p>${body}
      <div class="btn-row">${w.step > 1 ? b("back", "Back") : ""}${w.step < 4 ? b("next", "Next", "primary") : b("create", "Create server", "primary")}
        ${w.step === 1 ? b("create", "Create now") : ""}<span class="fill"></span>${b("cancel", "Cancel")}</div>
      <p class="hint" id="wizNote" role="status"></p>
      <p class="hint">By starting a server you accept the <a href="https://aka.ms/MinecraftEULA" target="_blank" rel="noopener">Minecraft EULA</a>.</p>`;
    wizButtons();
    if (w.step === 2 && w.address === "playit" && w.draft) wizPlayitPoll(w.playit.step ? 2500 : 0);
  }

  const wizShown = (w) => wiz === w && mcSel === "new";

  // What a step still needs before you can go on.
  const wizMissing = (w, step) => (step === 1 && w.world === "import" && !w.file)
    || (step === 2 && w.address === "playit" && !w.draft?.playit_address)
    || (step === 3 && w.starter === "railway" && !(w.draft?.gate_token && /^[a-z0-9-]+(\.[a-z0-9-]+)+(:\d{1,5})?$/i.test(w.gate.trim())));

  function wizButtons() {
    const w = wiz;
    if (w.busy) return $$("#mcWiz button, #mcWiz input").forEach((x) => (x.disabled = true));
    const set = (act, off) => { const x = $(`#mcWiz [data-wiz="${act}"]`); if (x) x.disabled = off; };
    set("next", wizMissing(w, w.step));
    set("create", [1, 2, 3].some((n) => wizMissing(w, n)));
  }

  function wizInput(e) {
    const { name, type, value, checked, files } = e.target;
    if (type === "file") {
      const f = files[0];
      if (!f) return;
      if (!mcZipOk(f)) return;
      wiz.file = f;
      return wizRender();
    }
    wiz[name] = type === "checkbox" ? checked : value;
    if (type !== "radio" && type !== "checkbox") return wizButtons(); // typing must not draw the page again
    if (name === "address" && value === "minekube" && !wiz.minekube) {
      const slug = mcAddrName(wiz.name).slice(0, 11).replace(/-$/, "") || "mc";
      wiz.minekube = `${slug}-${Math.random().toString(36).slice(2, 6).padEnd(4, "0")}`;
    }
    wizRender();
    $(`#mcWiz input[name="${name}"]${type === "radio" ? ":checked" : ""}`).focus();
    if (name === "starter" && value === "railway" && !wiz.draft?.gate_token) wizGate();
  }

  const mcAddrName = (v) => v.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

  function wizBody(w, draft) {
    const { ram_mb, cpu, cpu_min } = MC_PRESETS.find((p) => p.id === w.size);
    const minekube = w.address === "minekube";
    return {
      name: w.name, ram_mb, cpu, cpu_min, mode: w.mode, address: w.address, minekube_name: minekube ? w.minekube : "",
      props: { "white-list": minekube && w.whitelist, "max-players": w.size === "large" ? 20 : 10 },
      draft: draft && (w.address === "playit" ? "playit" : "yes"),
    };
  }

  // Makes the server if it is not there yet. Two clicks at once share one request.
  async function wizDraft(w) {
    if (w.draft) return w.draft;
    w.making ||= api("POST", "/api/mc/servers", wizBody(w, true)).finally(() => (w.making = null));
    const j = await w.making;
    w.draft ||= j.server;
    mcLoad();
    return w.draft;
  }

  async function wizGate() {
    const w = wiz;
    w.gateError = "";
    try {
      const d = await wizDraft(w);
      const j = await api("POST", `/api/mc/servers/${d.id}/gate`, { action: "on" });
      w.draft = { ...d, ...j.server };
    } catch (e) {
      w.gateError = e.message;
    }
    if (wizShown(w) && w.step === 3) wizRender();
  }

  let wizPlayitT = null;
  function wizPlayitPoll(delay) {
    const w = wiz;
    clearTimeout(wizPlayitT);
    if (["off", "ready", "bad_key"].includes(w.playit.step)) return;
    wizPlayitT = setTimeout(() => {
      if (!wizShown(w) || w.step !== 2 || w.address !== "playit") return;
      if (document.hidden) return wizPlayitPoll(2500); // the user is approving it in the other tab
      wizPlayitDo("check", w, true);
    }, w.playit.step === "problem" ? 8000 : delay);
  }

  async function wizPlayitDo(action, w, quiet = false) {
    try {
      const d = await wizDraft(w);
      const j = await api("POST", `/api/mc/servers/${d.id}/playit/${action}`);
      w.playit = j;
      w.draft = { ...w.draft, playit_secret_set: ["pending", "ready", "problem", "bad_key"].includes(j.step), playit_address: j.address || "" };
    } catch (e) {
      if (!quiet) toast(e.message, true);
      if (wizShown(w) && w.step === 2) wizPlayitPoll(5000);
      return null;
    }
    if (wizShown(w) && w.step === 2 && w.address === "playit") wizRender();
    return w.playit;
  }

  async function wizPlayitClick(action) {
    const w = wiz;
    if (action !== "check" && !w.name.trim()) return toast("Give the server a name first", true);
    if (action === "disconnect" && !confirm("Disconnect playit.gg? The fixed address is deleted.")) return;
    // Open the tab during the click, or the browser blocks it as a popup.
    const tab = action === "connect" && !w.draft?.playit_secret_set ? window.open("", "_blank") : null;
    const j = await wizPlayitDo(action, w);
    if (tab && j?.step === "waiting") { tab.opener = null; tab.location = j.url; }
    else tab?.close();
  }

  async function wizClick(act) {
    const w = wiz;
    if (act === "gate") {
      wizGate();
      return wizRender();
    }
    if (act === "cancel") {
      if (w.draft) {
        if (!confirm("Stop making this server? What you set up here is deleted.")) return;
        try {
          await api("DELETE", `/api/mc/servers/${w.draft.id}`);
        } catch (e) {
          return toast(e.message, true);
        }
        mcServers = mcServers.filter((s) => s.id !== w.draft.id);
      }
      wiz = wizStart();
      const first = mcServers.find((s) => !s.draft);
      if (first) return mcSelect(first.id);
      mcSel = null;
      mcRenderList();
      return mcRenderDetail();
    }
    if (act !== "back") {
      w.name = w.name.trim();
      if (!w.name) {
        toast("Give the server a name", true);
        return $('#mcWiz input[name="name"]')?.focus();
      }
      if (w.address === "minekube") {
        w.minekube = mcAddrName(w.minekube);
        if (w.minekube.length < 4) return toast("The Minekube name needs at least 4 letters or numbers", true);
      }
    }
    if (act !== "create") {
      w.step = act === "back" ? w.step - 1 : Math.min(4, w.step + 1);
      wizRender();
      // Keep the choices, so the steps can go on after a refresh.
      if (w.draft) api("PATCH", `/api/mc/servers/${w.draft.id}`, wizBody(w, true)).catch(() => {});
      if (w.starter === "railway" && !wizMissing(w, 3)) api("POST", `/api/mc/servers/${w.draft.id}/gate`, { address: w.gate.trim() }).catch(() => {});
      return;
    }
    w.busy = true;
    wizButtons();
    const note = (text) => { if (wizShown(w) && $("#wizNote")) $("#wizNote").textContent = text; };
    let id;
    try {
      note("Creating the server…");
      id = (await wizDraft(w)).id;
      const url = `/api/mc/servers/${id}`;
      if (w.world === "import" && w.restored !== w.file) {
        if (w.imported?.file !== w.file) w.imported = { file: w.file, name: (await mcUpload(w.file, id, note)).name };
        note("Putting the world in place…");
        await api("POST", `${url}/backups/${encodeURIComponent(w.imported.name)}/restore`);
        w.restored = w.file;
      }
      note("Almost done…");
      if (w.starter === "railway") await api("POST", `${url}/gate`, { address: w.gate.trim() });
      else if (w.draft.gate_token) await api("POST", `${url}/gate`, { action: "off" });
      await api("POST", `${url}/wake`, { action: w.starter === "link" ? "on" : "off" });
      await api("PATCH", url, wizBody(w, false));
    } catch (e) {
      toast(`Not created yet: ${e.message}`, true);
      w.busy = false;
      if (wizShown(w)) wizRender();
      return note(`Not created yet (${e.message}). You can press Create again.`);
    }
    mcTodoSet(id, { whitelist: w.address === "minekube" && w.whitelist, link: w.starter === "link" });
    toast("Server created");
    const show = wizShown(w);
    wiz = wizStart();
    if (show) mcTab = "console";
    const j = await api("GET", "/api/mc/servers").catch(() => null);
    if (j) mcServers = j.servers;
    if (show) mcSelect(id);
    mcLoad();
  }

  /* What is left to do for a new server. Kept in this browser until it is done or closed. */
  const mcTodoGet = (id) => JSON.parse(localStorage.getItem(`mcTodo:${id}`) || "null");
  const mcTodoSet = (id, todo) => (todo ? localStorage.setItem(`mcTodo:${id}`, JSON.stringify(todo)) : localStorage.removeItem(`mcTodo:${id}`));

  function mcTodoRender(s) {
    const box = $("#mcTodo");
    const todo = s && mcTodoGet(s.id);
    if (todo && !todo.started && s.state.status === "running") mcTodoSet(s.id, Object.assign(todo, { started: true }));
    const btn = (act, label) => `<button type="button" class="btn sm" data-todo="${act}">${label}</button>`;
    const items = !todo ? [] : [
      [todo.started, "Press Start", ""],
      todo.whitelist && [todo.listed, "While the server is on, add yourself and your friends to the whitelist", btn("players", "Players")],
      todo.link && s.wake_token && [todo.shared, "Send the friends link to your friends", btn("link", "Copy link")],
    ].filter(Boolean);
    box.hidden = items.every(([done]) => done);
    if (box.hidden) return;
    const html = `<div class="row"><b>What is left to do</b><span class="fill"></span>${btn("close", "Close")}</div>
      <ol>${items.map(([done, text, b]) => `<li class="${done ? "done" : ""}">${done ? "✓ " : ""}${text} ${done ? "" : b}</li>`).join("")}</ol>`;
    if (box._html !== html) box.innerHTML = box._html = html;
  }

  function mcTodoClick(act, s) {
    if (act === "close") mcTodoSet(s.id, null);
    if (act === "players") return mcSetTab("players");
    if (act === "link") {
      copy(`${location.origin}/join/${s.wake_token}`, "Link");
      mcTodoSet(s.id, { ...mcTodoGet(s.id), shared: true });
    }
    mcTodoRender(s);
  }

  /* ---- friends link: a page where friends can start this server */
  function mcWakeRender(s) {
    $("#mcWakeFld").hidden = !s;
    if (!s) return;
    const btn = (act, label, cls = "") => `<button type="button" class="btn sm ${cls}" data-wake="${act}">${label}</button>`;
    const link = s.wake_token ? `${location.origin}/join/${s.wake_token}` : "";
    const html = link
      ? `<p>Friends open this link to start the server and see the join address. They can't stop or change anything.</p>
        <p><code class="mono">${esc(link)}</code></p>
        <div class="row"><button type="button" class="btn sm primary" data-copy="${esc(link)}" data-copy-what="Link">Copy link</button>
        <a class="btn sm" href="${esc(link)}" target="_blank" rel="noopener">Open</a>${btn("new", "New link")}${btn("off", "Turn off")}</div>`
      : `<p>Let friends start this server without your password. Anyone with the link can start it, which uses your Modal credits.</p>
        <div class="row">${btn("on", "Make a link", "primary")}</div>`;
    const box = $("#mcWake");
    if (box._html !== html) box.innerHTML = box._html = html;
  }

  /* ---- join to start: a sleeping listener on Railway starts the server when someone joins */
  // The steps to put the listener on Railway. A one-button setup comes later.
  function mcRailwayHtml(s) {
    const gate = `${location.origin}/api/gate/`;
    const cli = "npx -y @railway/cli";
    const setup = (token) => [`${cli} init --name cubby`, `${cli} add --service minecraft --variables "GATE_URL=${gate}${token}"`,
      `${cli} up --service minecraft`, `${cli} tcp-proxy create --port 25565 --service minecraft`].join("\n");
    const code = (shown, text) => `<div class="row gate-row"><code class="mono">${esc(shown)}</code><button type="button" class="btn sm" data-copy="${esc(text)}" data-copy-what="Command">Copy</button></div>`;
    return `<ol class="rail-steps">
      <li>Open a terminal in the <span class="mono">railway</span> folder of this project and log in (free account):${code(`${cli} login`, `${cli} login`)}</li>
      <li>Run these commands one by one:${code(setup("…"), setup(s.gate_token))}</li>
      <li>On the <a href="https://railway.com/dashboard" target="_blank" rel="noopener">Railway website</a>: the service → Settings → Deploy → Serverless → turn on, then deploy again. The Free plan always sleeps, so you can skip this there.</li>
      <li>Paste the address that the last command shows:</li></ol>`;
  }

  function mcGateRender(s) {
    $("#mcGateFld").hidden = !s;
    if (!s) return;
    const btn = (act, label, cls = "") => `<button type="button" class="btn sm ${cls}" data-gate="${act}">${label}</button>`;
    const who = s.gate_who || "anyone";
    const pick = (v, label, sub) => `<label><input type="radio" name="gate_who" data-gate-set="who" value="${v}" ${who === v ? "checked" : ""}> ${label} <small>${sub}</small></label>`;
    const names = (s.gate_names || []).join(", ");
    const html = !s.gate_token
      ? `<p>Friends join one fixed address in Minecraft, and the server starts by itself. Then their game goes on to your real address, so playing does not go through Railway. You need a free Railway account.</p>
        <div class="row">${btn("on", "Turn on", "primary")}</div>`
      : `${s.gate_address ? `<p>Friends join with this address, also when the server is off:</p>
          <div class="row gate-row"><code class="mono">${esc(s.gate_address)}</code><button type="button" class="btn sm" data-copy="${esc(s.gate_address)}">Copy</button></div>`
        : "<p>Almost there. Set up the listener on Railway, then paste its address below.</p>"}
        <div class="gate-who" role="radiogroup" aria-label="Who can start the server"><b>Who can start the server</b>
          ${pick("anyone", "Anyone", "everyone who knows the address")}
          ${pick("whitelist", "Whitelisted players", "the whitelist and operators in the Players tab")}
          ${pick("custom", "Custom", "only the players you type here")}</div>
        ${who === "custom" ? `<label class="fld"><span>Players who can start it</span><input data-gate-set="names" value="${esc(names)}" placeholder="Steve, Alex" autocomplete="off" spellcheck="false"></label>` : ""}
        <p class="hint">Minecraft older than 1.20.5 shows the real address to join instead. Restart the server once after turning this on.</p>
        <p class="hint">This is only about starting. When the server is on, its own whitelist and bans decide who gets in.</p>
        <details ${s.gate_address ? "" : "open"}><summary>Railway setup</summary>
          ${mcRailwayHtml(s)}
          <label class="fld"><span>Address from Railway</span><input data-gate-set="address" value="${esc(s.gate_address || "")}" placeholder="name.proxy.rlwy.net:12345" autocomplete="off" spellcheck="false"></label></details>
        <div class="row">${btn("off", "Turn off")}</div>`;
    const box = $("#mcGate");
    if (box._html !== html) box.innerHTML = box._html = html;
  }

  async function mcGateSend(s, body) {
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/gate`, body);
      const i = mcServers.findIndex((x) => x.id === s.id);
      if (i >= 0) mcServers[i] = { ...mcServers[i], gate_token: undefined, gate_address: undefined, ...j.server };
      toast(body.action === "off" ? "Join to start is off" : "Saved");
    } catch (e) {
      toast(e.message, true);
      $("#mcGate")._html = ""; // show the saved values again
    }
    mcRenderDetail();
  }

  async function mcWakeClick(btn, s) {
    const action = btn.dataset.wake;
    if (action === "new" && !confirm("Make a new link? The old link stops working.")) return;
    if (action === "off" && !confirm("Turn the friends link off? The link stops working.")) return;
    btn.disabled = true;
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/wake`, { action });
      toast(j.wake_token ? "Friends link is ready" : "Friends link is off");
    } catch (e) {
      toast(e.message, true);
    }
    btn.disabled = false;
    await mcLoad();
  }

  function mcFillForm(s) {
    const f = $("#mcForm");
    const d = s;
    f.name.value = d.name;
    mcEnsureVersion(d.version);
    f.version.value = d.version;
    f.ram_mb.value = String(d.ram_mb);
    f.cpu.value = String(Math.round(d.cpu));
    f.cpu_min.value = String(d.cpu_min);
    $$('input[name="mode"]', f).forEach((el) => (el.checked = el.value === d.mode));
    f.idle_min.value = String(d.idle_min);
    f.max_hours.value = String(d.max_hours);
    $$('input[name="address"]', f).forEach((r) => (r.checked = r.value === (d.address || "modal")));
    f.playit_secret.value = "";
    f.minekube_name.value = d.minekube_name || "";
    if (mcPlayit.id !== s.id) mcPlayit = { id: s.id, step: "" };
    const p = d.props || {};
    $$("[name^='p.']", f).forEach((el) => {
      const k = el.name.slice(2);
      if (el.type === "checkbox") el.checked = !!p[k];
      else el.value = p[k] ?? "";
    });
    mcFormChanged();
    $("#mcAdv").open = !mcPresetOf(mcSizeOf(f));
  }

  function mcEnsureVersion(v) {
    const sel = $("#mcVersionSel");
    if (v && !$$("option", sel).some((o) => o.value === v)) sel.add(new Option(v, v));
  }

  const mcSizeOf = (f) => ({
    ram_mb: Number(f.ram_mb.value), cpu: Number(f.cpu.value), cpu_min: Number(f.cpu_min.value),
    mode: f.querySelector('input[name="mode"]:checked')?.value || "flex",
  });
  const mcPresetOf = (c) => MC_PRESETS.find((p) => p.ram_mb === c.ram_mb && p.cpu === c.cpu && p.cpu_min === c.cpu_min);

  function mcFormChanged(e) {
    const f = $("#mcForm");
    if (Number(f.cpu_min.value) > Number(f.cpu.value)) {
      // Reserved can't be more than max: move the one the user did not touch.
      if (e?.target?.name === "cpu") f.cpu_min.value = f.cpu.value;
      else f.cpu.value = f.cpu_min.value;
    }
    const size = mcSizeOf(f);
    const preset = mcPresetOf(size);
    $("#mcPresets").innerHTML = MC_PRESETS.map((p) => {
      const price = mcPrice({ ...p, mode: size.mode });
      return `<button type="button" class="size-opt" data-mc-preset="${p.id}" aria-pressed="${p === preset}">
        <strong>${p.label}</strong><span>${p.sub}</span><span class="mono">${p.ram_mb / 1024} GB${price ? " · from " + usd(price.low) + "/h" : ""}</span></button>`;
    }).join("");
    const playit = f.querySelector('input[name="address"]:checked')?.value === "playit";
    $$(".playit-only", f).forEach((el) => (el.hidden = !playit));
    const minekube = f.querySelector('input[name="address"]:checked')?.value === "minekube";
    $$(".minekube-only", f).forEach((el) => (el.hidden = !minekube));
    if (minekube) {
      const clean = (v) => v.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
      const n = f.minekube_name;
      n.value = clean(n.value);
      if (n.value.length < 4) n.value = `${clean(n.value || f.name.value).slice(0, 11) || "mc"}-${Math.random().toString(36).slice(2, 6).padEnd(4, "0")}`;
      $("#mcMinekubeAddr").textContent = `${n.value}.play.minekube.net`;
      if (e?.target?.name === "address" && !f["p.white-list"].checked) {
        f["p.white-list"].checked = true;
        toast("Whitelist is on, because Minekube has a public server list");
      }
    }
    if (playit) {
      mcPlayitRender();
      if (!mcPlayit.step) mcPlayitPoll(0);
    }
    const p = mcPrice(size);
    $("#mcCost").textContent = p
      ? `While on: about ${usd(p.low)} per hour${usd(p.high) !== usd(p.low) ? ` when quiet, up to ${usd(p.high)} when very busy` : ""}. While stopped you pay nothing (only storage).`
      : "";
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
      name: f.name.value.trim(), version: f.version.value, ...mcSizeOf(f),
      idle_min: Number(f.idle_min.value), max_hours: Number(f.max_hours.value),
      address: f.querySelector('input[name="address"]:checked')?.value || "modal",
      props: {},
    };
    if (body.address === "minekube") body.minekube_name = f.minekube_name.value;
    if (f.playit_secret.value.trim()) body.playit_secret = f.playit_secret.value.trim();
    $$("[name^='p.']", f).forEach((el) => {
      const k = el.name.slice(2);
      body.props[k] = el.type === "checkbox" ? el.checked : el.type === "number" ? Number(el.value || 0) : el.value;
    });
    return body;
  }

  /* ---- playit.gg: connect once per server, then the address never changes */
  let mcPlayit = { id: null, step: "" }; // last answer of the playit check
  let mcPlayitT = null;

  function mcPlayitRender() {
    const box = $("#mcPlayit");
    const s = mcCurrent();
    if (!s) return;
    $("#mcPlayitKey").hidden = s.playit_secret_set || !mcPlayitChosen();
    const html = mcPlayitHtml(s, mcPlayit.id === s.id ? mcPlayit : {});
    if (box._html !== html) box.innerHTML = box._html = html; // no redraw while nothing changed: keeps the focus
  }

  function mcPlayitHtml(s, p) {
    const btn = (act, label, cls = "") => `<button type="button" class="btn sm ${cls}" data-playit="${act}">${label}</button>`;
    const problem = p.problem ? `<p class="playit-problem">${esc(p.problem)}</p>` : "";
    let html;
    if (p.step === "waiting") {
      html = `<p><b>Approve it in the playit.gg tab.</b> Log in or make a free account there. This page continues by itself.</p>
        <div class="row"><a class="btn sm" href="${esc(p.url)}" target="_blank" rel="noopener">Open playit.gg again</a>${btn("cancel", "Cancel")}</div>`;
    } else if (!s.playit_secret_set) {
      html = `<p>Friends always join with the same address, and it usually has the best ping. You need a free playit.gg account.</p>${problem}
        <div class="row">${btn("connect", "Connect playit.gg", "primary")}</div>`;
    } else if (p.step === "ready" || (!p.step && s.playit_address)) {
      const addr = p.address || s.playit_address;
      html = `<p>Connected. Fixed address:</p><div class="row"><code class="mono">${esc(addr)}</code><button type="button" class="btn sm" data-copy="${esc(addr)}">Copy</button>${btn("disconnect", "Disconnect")}</div>${problem}`;
    } else if (p.step === "problem" || p.step === "bad_key") {
      const manual = p.step === "problem" ? `<p>Or do it by hand: on playit.gg, add a <b>Minecraft Java</b> tunnel to this agent with local port <span class="mono">25565</span>. The address then shows up here by itself.</p>` : "";
      html = `${problem}${manual}<div class="row">${p.step === "problem" ? btn("connect", "Try again", "primary") : ""}${btn("disconnect", "Disconnect")}</div>`;
    } else html = `<p>Connected. playit.gg is making your address…</p>${problem}<div class="row">${btn("disconnect", "Disconnect")}</div>`;
    return html;
  }

  const mcPlayitChosen = () => $("#mcForm").querySelector('input[name="address"]:checked')?.value === "playit";

  function mcPlayitPoll(delay = 2500) {
    clearTimeout(mcPlayitT);
    mcPlayitT = setTimeout(async () => {
      const s = mcCurrent();
      if (!s || view !== "minecraft" || mcTab !== "settings" || !mcPlayitChosen()) return;
      if (document.hidden) return mcPlayitPoll(); // the user is approving it in the other tab
      await mcPlayitDo("check", s, true);
    }, delay);
  }

  async function mcPlayitDo(action, s, quiet = false) {
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/playit/${action}`);
      if (mcSel !== s.id) return;
      const before = mcPlayit.step;
      mcPlayit = { ...j, id: s.id };
      const connected = ["pending", "ready", "problem", "bad_key"].includes(j.step);
      if (connected !== s.playit_secret_set || (j.address && j.address !== s.playit_address)) await mcLoad();
      if (j.step === "ready" && before && before !== "ready") {
        toast(j.live === "next" ? "playit.gg is ready. It works from the next start." : "playit.gg is ready");
      }
    } catch (e) {
      if (!quiet) toast(e.message, true);
    }
    mcPlayitRender();
    if (["waiting", "pending"].includes(mcPlayit.step)) mcPlayitPoll();
    else if (mcPlayit.step === "problem") mcPlayitPoll(8000);
    return mcPlayit;
  }

  async function mcPlayitClick(action, s) {
    if (action === "disconnect" && !confirm("Disconnect playit.gg? The fixed address of this server is deleted and friends can't use it any more.")) return;
    // Open the tab during the click, or the browser blocks it as a popup.
    const tab = action === "connect" && !s.playit_secret_set ? window.open("", "_blank") : null;
    await mcFlushSave();
    const j = await mcPlayitDo(action, s);
    if (tab && j?.step === "waiting") { tab.opener = null; tab.location = j.url; }
    else tab?.close();
    if (action === "disconnect") mcFillForm(mcCurrent());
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
      let j = await api("GET", `/api/mc/servers/${s.id}/log?since=${mcLogSeq}`);
      if (mcLogBoot && j.boot !== mcLogBoot) {
        // The server started again: its log starts at 1. Read it from the beginning.
        $("#mcConsole").textContent += "\n--- server started again ---\n";
        if (mcLogSeq) j = await api("GET", `/api/mc/servers/${s.id}/log?since=0`);
      }
      mcLogBoot = j.boot;
      if (j.lines && j.lines.length) {
        const pre = $("#mcConsole");
        const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40;
        pre.textContent += j.lines.map((l) => l[1]).join("\n") + "\n";
        if (pre.textContent.length > 300000) pre.textContent = pre.textContent.slice(-200000);
        if (atBottom) pre.scrollTop = pre.scrollHeight;
      }
      mcLogSeq = j.seq;
    } catch {
      /* not answering yet */
    }
  }

  /* ---- players */
  let mcPlayersT = null;

  async function mcLoadPlayers(first = false) {
    clearTimeout(mcPlayersT);
    const s = mcCurrent();
    if (!s || mcTab !== "players" || view !== "minecraft") return;
    if (first) $("#mcPlayerLists").innerHTML = '<p class="empty-note">Loading…</p>';
    if (!document.hidden) {
      try {
        const j = await api("GET", `/api/mc/servers/${s.id}/players`);
        if (mcSel === s.id) mcRenderPlayers(j, s);
      } catch (e) {
        $("#mcPlayerLists").innerHTML = `<p class="empty-note">${esc(e.message)}</p>`;
      }
    }
    mcPlayersT = setTimeout(mcLoadPlayers, 8000);
  }

  function mcRenderPlayers(j, s) {
    const on = j.live && s.state.status === "running";
    const todo = mcTodoGet(s.id);
    if (todo && !todo.listed && j.whitelist?.length) mcTodoSet(s.id, { ...todo, listed: true });
    $("#mcPlayersHint").hidden = on;
    $$("#mcPlayerForm button, #mcPlayerForm input").forEach((b) => (b.disabled = !on));
    const btn = (act, name, label, cls = "") => `<button type="button" class="btn sm ${cls}" data-player="${act}" data-name="${esc(name)}" ${on ? "" : "disabled"}>${label}</button>`;
    const isOp = new Set(j.ops);
    const list = (title, names, row, empty, extra = "") => `<div class="files-head"><strong>${title}${names.length ? ` (${names.length})` : ""}</strong>${extra}</div>
      <ul class="file-list">${names.length ? names.map((n) => `<li><span class="file-name mono">${esc(n)}</span>${row(n)}</li>`).join("") : `<li class="empty-note">${empty}</li>`}</ul>`;
    const wl = `<button type="button" class="btn sm" data-player="${j.whitelist_on ? "whitelist-off" : "whitelist-on"}">Turn ${j.whitelist_on ? "off" : "on"}</button>`;
    const html = list("Online", j.online, (n) => `${isOp.has(n) ? '<span class="badge-op">operator</span>' : btn("op", n, "Make operator")}${btn("kick", n, "Kick")}${btn("ban", n, "Ban", "danger")}`, "Nobody is online.")
      + list("Whitelist", j.whitelist, (n) => btn("whitelist-remove", n, "Remove"), j.whitelist_on ? "Empty: nobody can join except operators." : "Empty.", wl)
      + `<p class="hint">${j.whitelist_on ? "The whitelist is on: only these players and operators can join." : "The whitelist is off: everyone who knows the address can join."}</p>`
      + list("Operators", j.ops, (n) => btn("deop", n, "Remove"), "No operators. Operators can use all commands in the game.")
      + list("Banned", j.banned, (n) => btn("unban", n, "Unban"), "Nobody is banned.");
    const box = $("#mcPlayerLists");
    if (box._html !== html || !box.querySelector(".file-list")) box.innerHTML = box._html = html;
  }

  async function mcPlayerDo(action, name, s) {
    name = (name || "").trim();
    if (!action.startsWith("whitelist-o") && !/^[A-Za-z0-9_.]{1,20}$/.test(name)) return toast("Type a valid player name", true);
    if (action === "ban" && !confirm(`Ban ${name}? They can't join until you unban them.`)) return;
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/players`, { action, name });
      toast(j.text || "Done");
      if ($("#mcPlayerName").value.trim() === name) $("#mcPlayerName").value = "";
      if (action.startsWith("whitelist-o")) { // the same setting as in the Settings tab
        await mcLoad();
        $('#mcForm [name="p.white-list"]').checked = action === "whitelist-on";
      }
    } catch (e) {
      toast(e.message, true);
    }
    mcLoadPlayers();
  }

  /* ---- import a world (sent in parts, so large files and slow uploads work) */
  const IMPORT_PART = 8 * 1024 * 1024; // same as in servers/routes.py
  let mcImporting = false;

  function mcZipOk(file) {
    const bad = !/\.zip$/i.test(file.name) ? "Choose a .zip file" : file.size > 10 * 1024 ** 3 ? "The file is larger than 10 GB" : "";
    if (bad) toast(bad, true);
    return !bad;
  }

  // Uploads the world and makes a backup of it. Gives the name of that backup.
  async function mcUpload(file, sid, note) {
    if (mcImporting) throw new Error("An import is already running.");
    mcImporting = true;
    const warn = (e) => e.preventDefault();
    addEventListener("beforeunload", warn); // closing the page stops the upload
    const base = `/api/mc/servers/${sid}/import/`;
    const uid = Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");
    try {
      const parts = Math.max(1, Math.ceil(file.size / IMPORT_PART));
      let next = 0;
      let done = 0;
      const worker = async () => {
        while (next < parts) {
          const n = next++;
          const blob = file.slice(n * IMPORT_PART, (n + 1) * IMPORT_PART);
          for (let attempt = 1; ; attempt++) {
            try { await api("PUT", `${base}${uid}/${n}`, undefined, blob); break; }
            catch (e) { if (attempt >= 3) { next = parts; throw e; } await new Promise((r) => setTimeout(r, 1500 * attempt)); }
          }
          done += 1;
          note(`Uploading ${file.name}: ${Math.round((done / parts) * 100)}%. Keep this page open.`);
        }
      };
      note(`Uploading ${file.name}: 0%. Keep this page open.`);
      await Promise.all([worker(), worker(), worker()]);
      removeEventListener("beforeunload", warn);
      note("Checking the world…");
      const { call } = await api("POST", base + uid, { parts });
      let j;
      do {
        await new Promise((r) => setTimeout(r, 2000));
        j = await api("GET", base + call);
      } while (j.busy);
      return j;
    } finally {
      removeEventListener("beforeunload", warn);
      mcImporting = false;
    }
  }

  async function mcImport(file, s) {
    if (!mcZipOk(file)) return;
    const note = (text) => { $("#mcImportNote").textContent = text; };
    try {
      const j = await mcUpload(file, s.id, note);
      note(`Imported as ${j.name}${j.version ? ` (Minecraft ${j.version})` : ""}. Press Restore next to it to use this world.`);
      toast("World imported");
    } catch (e) {
      note(`Import failed: ${e.message}`);
      toast(e.message, true);
    }
    if (mcSel === s.id) mcLoadFiles();
  }

  /* ---- plugin finder */
  let mcInstalled = new Set();
  let mcUpdates = {}; // file name -> newer version
  let mcUpdatesFor = null;
  let mcFound = [];
  let mcFoundFor = null;

  async function mcFind() {
    const s = mcCurrent();
    if (!s) return;
    mcFoundFor = s.id;
    mcFound = [];
    $("#mcFound").innerHTML = '<li class="empty-note">Searching…</li>';
    try {
      const q = $("#mcFindText").value.trim();
      const j = await api("GET", `/api/mc/servers/${s.id}/plugins/search?q=${encodeURIComponent(q)}`);
      if (mcSel !== s.id) return;
      mcFound = j.results;
      mcRenderFound(j.version);
    } catch (e) {
      $("#mcFound").innerHTML = `<li class="empty-note">${esc(e.message)}</li>`;
    }
  }

  function mcRenderFound(version = "") {
    if (!mcFound.length) {
      if (version) $("#mcFound").innerHTML = `<li class="empty-note">Nothing found for Minecraft ${esc(version)}.</li>`;
      return;
    }
    const big = new Intl.NumberFormat("en", { notation: "compact" });
    $("#mcFound").innerHTML = mcFound.map((p) => `<li class="found">
      <span class="file-name"><a href="https://modrinth.com/plugin/${esc(p.slug)}" target="_blank" rel="noopener">${esc(p.title)}</a><small>${esc(p.about)}</small></span>
      <span class="file-meta">${big.format(p.downloads)} downloads</span>
      ${mcInstalled.has(p.id) ? '<span class="badge-op">installed</span>' : `<button type="button" class="btn sm" data-plugin-install="${esc(p.id)}">Install</button>`}</li>`).join("");
  }

  async function mcInstall(btn, s) {
    btn.disabled = true;
    btn.textContent = "Installing…";
    try {
      const j = await api("POST", `/api/mc/servers/${s.id}/plugins/install`, { id: btn.dataset.pluginInstall });
      toast(`Installed ${j.installed.join(", ")}${s.state.status === "stopped" ? "" : ". Works from the next start"}`);
      mcUpdates = {};
    } catch (e) {
      toast(e.message, true);
    }
    mcLoadFiles();
  }

  async function mcCheckUpdates(btn, s) {
    btn.disabled = true;
    try {
      const j = await api("GET", `/api/mc/servers/${s.id}/plugins/updates`);
      mcUpdatesFor = s.id;
      mcUpdates = Object.fromEntries(j.plugins.filter((p) => p.update).map((p) => [p.file, p.new]));
      const n = Object.keys(mcUpdates).length;
      const none = j.plugins.filter((p) => !p.new).map((p) => p.title);
      toast(none.length ? `No version for Minecraft ${j.version}: ${none.join(", ")}` : n ? `${n} update${n > 1 ? "s" : ""} found` : "All plugins from the finder are up to date", none.length > 0);
    } catch (e) {
      toast(e.message, true);
    }
    btn.disabled = false;
    mcLoadFiles();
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
          <span class="file-name">${p.title ? `<a href="https://modrinth.com/plugin/${esc(p.slug)}" target="_blank" rel="noopener">${esc(p.title)}</a>` : `<span class="mono">${esc(p.name)}</span>`}</span>
          <span class="file-meta">${p.version ? esc(p.version) + " · " : ""}${fmtSize(p.size)}</span>
          ${mcUpdates[p.name] && mcUpdatesFor === s.id ? `<button type="button" class="btn sm primary" data-plugin-install="${esc(p.id)}">Update to ${esc(mcUpdates[p.name])}</button>` : ""}
          <button type="button" class="btn sm danger" data-mc-del="plugins/${esc(p.name)}" aria-label="Delete plugin">✕</button></li>`).join("")
        : `<li class="empty-note">No plugins. Find one below, or upload a .jar file.</li>`;
      mcInstalled = new Set(j.plugins.map((p) => p.id).filter(Boolean));
      if (mcFoundFor !== s.id) mcFind();
      else mcRenderFound();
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
    // Saved on its own, not with the rest of the settings form.
    $("#mcGate").addEventListener("input", (e) => e.stopPropagation());
    $("#mcGate").addEventListener("change", (e) => {
      e.stopPropagation();
      const s = mcCurrent();
      if (s && e.target.dataset.gateSet) mcGateSend(s, { [e.target.dataset.gateSet]: e.target.value });
    });
    $("#viewMinecraft").addEventListener("click", async (e) => {
      const t = e.target.closest("button, a");
      if (!t) return;
      if (t.dataset.mcId) return mcSelect(t.dataset.mcId);
      if (t.hasAttribute("data-mc-new") || t.id === "mcNewBtn") {
        mcLoadVersions();
        return mcSelect("new");
      }
      if (t.dataset.copy) return copy(t.dataset.copy, t.dataset.copyWhat || "Address");
      if (t.dataset.tab) return mcSetTab(t.dataset.tab);
      if (t.dataset.mcPreset) {
        const p = MC_PRESETS.find((x) => x.id === t.dataset.mcPreset);
        const f = $("#mcForm");
        for (const k of ["ram_mb", "cpu", "cpu_min"]) f[k].value = String(p[k]);
        mcFormChanged();
        mcQueueSave(300);
        return $(`[data-mc-preset="${p.id}"]`).focus();
      }
      const s = mcCurrent();
      if (t.dataset.wiz) return wizClick(t.dataset.wiz);
      if (t.dataset.playit && mcSel === "new") return wizPlayitClick(t.dataset.playit);
      if (!s) return;
      if (t.dataset.player && t.type !== "submit") return mcPlayerDo(t.dataset.player, t.dataset.name || $("#mcPlayerName").value, s);
      if (t.dataset.pluginInstall) return mcInstall(t, s);
      if (t.id === "mcPluginUpdates") return mcCheckUpdates(t, s);
      if (t.dataset.wake) return mcWakeClick(t, s);
      if (t.dataset.todo) return mcTodoClick(t.dataset.todo, s);
      if (t.dataset.gate) {
        if (t.dataset.gate === "off" && !confirm("Turn join to start off? The Railway address stops working for this server.")) return;
        return mcGateSend(s, { action: t.dataset.gate });
      }
      if (t.dataset.playit) return mcPlayitClick(t.dataset.playit, s);
      if (t.hasAttribute("data-fixed-address")) {
        mcSetTab("settings");
        $('#mcForm input[name="address"][value="playit"]').checked = true;
        mcFormChanged();
        return $("#mcPlayit").scrollIntoView({ block: "center", behavior: "smooth" });
      }
      if (t.id === "mcStartBtn") {
        t.disabled = true;
        toast("Starting server…");
        return mcAction(async () => {
          await mcFlushSave(); // start with the newest settings
          await api("POST", `/api/mc/servers/${s.id}/start`);
        });
      }
      if (t.id === "mcStopBtn") {
        const force = t.textContent.startsWith("Force");
        if (force && !confirm("Force stop ends the server without saving the last minutes. Continue?")) return;
        return mcAction(() => api("POST", `/api/mc/servers/${s.id}/stop`, { force }), force ? "Stopped" : "Saving world and stopping…");
      }
      if (t.id === "mcDeleteBtn") {
        if (!confirm(`Delete "${s.name}" with its world, plugins and backups? This cannot be undone.`)) return;
        mcDirty = null;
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

    $("#mcForm").addEventListener("change", (e) => { mcFormChanged(e); mcQueueSave(300); });
    $("#mcForm").addEventListener("input", (e) => { if (/^(text|password|number)$/.test(e.target.type)) mcQueueSave(1000); });
    document.addEventListener("visibilitychange", () => { if (document.hidden) mcFlushSave(); });
    $("#mcForm").addEventListener("focusin", (e) => { if (e.target.name === "version") mcLoadVersions(); });
    $("#mcForm").addEventListener("submit", (e) => {
      e.preventDefault();
      mcFlushSave(); // Enter key
    });
    $("#mcWiz").addEventListener("submit", (e) => {
      e.preventDefault();
      const next = $('#mcWiz [data-wiz="next"]'); // Enter key
      if (next && !next.disabled) wizClick("next");
    });
    $("#mcWiz").addEventListener("input", wizInput);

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

    $("#mcPlayerForm").addEventListener("submit", (e) => {
      e.preventDefault();
      if (mcCurrent()) mcPlayerDo("whitelist-add", $("#mcPlayerName").value, mcCurrent());
    });

    $("#mcFindForm").addEventListener("submit", (e) => { e.preventDefault(); mcFind(); });

    $("#mcImportInput").addEventListener("change", (e) => {
      const file = e.target.files[0];
      e.target.value = "";
      if (file && mcCurrent()) mcImport(file, mcCurrent());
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
  const WIN_FORCE_AFTER = 60000;
  let winStopAt = 0; // when Stop was pressed (or first seen saving)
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
      homeRender();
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
    // Stop is grey while it works; Force stop shows up only when it takes too long.
    if (st === "stopped" || st === "error") winStopAt = 0;
    else if (st === "saving" && !winStopAt) winStopAt = Date.now();
    const slow = winStopAt && Date.now() - winStopAt > WIN_FORCE_AFTER;
    $("#winStopBtn").disabled = st === "stopped" || st === "error" || (!!winStopAt && !slow);
    $("#winStopBtn").textContent = slow ? "Force stop" : winStopAt ? "Stopping…" : "Stop";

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
    const busy = win && (win.status === "starting" || win.status === "saving" || winStopAt);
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

  async function winStop(force = false) {
    if (force && !confirm("Force stop ends Windows now. The disk save in progress is lost. Continue?")) return;
    winStopAt = Date.now();
    winRender();
    try {
      await api("POST", "/api/win/stop", { force });
      toast(force ? "Stopped" : "Saving and stopping…");
    } catch (e) {
      winStopAt = 0;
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
    $("#winStopBtn").addEventListener("click", () => winStop($("#winStopBtn").textContent.startsWith("Force")));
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

  /* =================================================================== Home */
  let homePollT = null;

  function homeRender() {
    if (view !== "home" || !mcLoaded) return;
    const pill = (state, text) => `<span class="status-pill sm" data-state="${state}"><span class="dot"></span>${esc(text)}</span>`;
    const btn = (act, label, cls, off = false, id = "") => `<button type="button" class="btn sm ${cls}" data-home="${act}" data-id="${esc(id)}" ${off ? "disabled" : ""}>${label}</button>`;
    const card = (o) => `<article class="panel home-card">
        <div class="mc-item-top"><strong>${esc(o.name)}</strong>${o.pill}</div>
        <p class="mc-item-sub mono">${esc(o.sub)}</p>
        ${o.address ? `<div class="home-addr"><code class="mono">${esc(o.address)}</code><button type="button" class="btn sm" data-home="copy" data-text="${esc(o.address)}">Copy</button></div>` : ""}
        ${o.note ? `<p class="hint">${esc(o.note)}</p>` : ""}
        <div class="btn-row">${o.buttons}</div>
      </article>`;
    let on = 0;
    let players = 0;
    let low = 0;
    let high = 0;

    const cards = mcServers.map((s) => {
      const st = s.state.status;
      if (s.draft) {
        return card({ name: s.name, pill: pill("stopped", "Not finished"), sub: "Minecraft", note: "",
          buttons: `<a class="btn sm primary" href="#minecraft" data-home="draft" data-id="${esc(s.id)}">Continue</a>` });
      }
      const off = st === "stopped" || st === "error";
      const n = (s.state.players || []).length;
      if (!off) {
        on += 1;
        players += n;
        low += s.cost_hour.low;
        high += s.cost_hour.high;
      }
      const j = s.state.join;
      return card({
        name: s.name, pill: pill(MC_PILL[st] || "stopped", MC_LABEL[st] || st),
        sub: `Minecraft ${s.state.version && !off ? s.state.version : s.version} · ${st === "running" ? `${n} online` : mcPriceText(s.cost_hour)}`,
        address: st === "running" && j ? j[s.address] || j.modal : "",
        note: st === "error" ? s.state.error : off ? "" : s.state.step && st !== "running" ? s.state.step : "",
        buttons: (off ? btn("start", "Start", "primary", false, s.id) : btn("stop", st === "stopping" ? "Stopping…" : "Stop", "danger", st === "stopping", s.id))
          + `<a class="btn sm" href="#minecraft/${esc(s.id)}">Open</a>`,
      });
    });

    if (win) {
      const st = win.status;
      const off = st === "stopped" || st === "error";
      const size = win.sizes?.[off ? winSize : win.size || winSize];
      if (!off) {
        on += 1;
        low += size?.cost_hour || 0;
        high += size?.cost_hour || 0;
      }
      const saving = st === "saving" || !!winStopAt;
      cards.push(card({
        name: "Windows VPS", pill: pill({ starting: "starting", running: "running", saving: "stopping", error: "error" }[st] || "stopped", WIN_LABEL[st] || st),
        sub: size ? `${size.label} · ${usd(size.cost_hour)}/h` : "Windows Server 2025",
        note: st === "error" ? win.error : st === "starting" ? win.step : "",
        buttons: (off ? btn("win-start", "Start", "primary") : btn("win-stop", saving ? "Stopping…" : "Stop", "danger", saving)) + '<a class="btn sm" href="#windows">Open</a>',
      }));
    }

    const tile = (label, value) => `<div class="tile"><div class="tile-label">${label}</div><div class="tile-value">${value}</div></div>`;
    const total = mcServers.filter((s) => !s.draft).length + (win ? 1 : 0);
    const put = (el, html) => { if (el._html !== html) el.innerHTML = el._html = html; }; // no redraw while nothing changed: keeps the focus
    put($("#homeTiles"), tile("On now", `${on} of ${total}`) + tile("Players online", players) + tile("Cost now", on ? mcPriceText({ low, high }) : "$0.00/h"));
    if (!mcServers.length) {
      cards.unshift('<div class="empty-card"><strong>No Minecraft servers yet</strong><p>A server runs only while you play, and stops itself when it is empty.</p><a class="btn sm primary" href="#minecraft" data-home="new">New server</a></div>');
    }
    put($("#homeList"), cards.join(""));
  }

  function homeSchedule() {
    clearTimeout(homePollT);
    if (view !== "home" || document.hidden) return;
    const busy = mcServers.some((s) => !["stopped", "running", "error"].includes(s.state.status)) || ["starting", "saving"].includes(win?.status);
    homePollT = setTimeout(homeLoad, busy ? 2500 : 6000);
  }

  async function homeLoad() {
    await Promise.all([mcLoad(), winLoad()]);
    homeSchedule();
  }

  function initHome() {
    $("#viewHome").addEventListener("click", async (e) => {
      const t = e.target.closest("[data-home]");
      if (!t) return;
      const { home: act, id } = t.dataset;
      // The link itself opens the Minecraft page.
      if (act === "new") {
        mcLoadVersions();
        return mcSelect("new");
      }
      if (act === "draft") return mcSelect(id);
      if (act === "copy") return copy(t.dataset.text, "Address");
      t.disabled = true;
      if (act === "start") await mcAction(() => api("POST", `/api/mc/servers/${id}/start`), "Starting server…");
      if (act === "stop") await mcAction(() => api("POST", `/api/mc/servers/${id}/stop`, { force: false }), "Saving world and stopping…");
      if (act === "win-start") await winStart();
      if (act === "win-stop") await winStop();
      $("#homeList")._html = ""; // the button works again when it failed
      homeRender();
      homeSchedule();
    });
  }

  /* =================================================================== view switching */
  function onView(name) {
    view = name;
    if (view === "home") {
      homeRender();
      homeLoad();
    } else clearTimeout(homePollT);
    if (view === "minecraft") {
      if (mcSel && !mcOpenFromUrl()) mcSyncUrl();
      mcLoad().then(() => { mcPollLog(); mcSchedule(); });
    } else clearTimeout(mcPollT);
    if (view === "windows") winLoad().then(winSchedule);
    else {
      clearTimeout(winPollT);
      if (winFrameOn) winRender(); // unloads the viewer (it keeps Windows awake while open)
    }
  }
  document.addEventListener("mcg:view", (e) => onView(e.detail));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    if (view === "home") homeLoad();
    if (view === "minecraft") mcSchedule();
    if (view === "windows") winSchedule();
  });

  initHome();
  initMinecraft();
  initWindows();
  onView(document.body.dataset.view || "home"); // the page from the address
  // Menu badges on load.
  setTimeout(() => { if (view !== "home") { mcLoad(); winLoad(); } }, 800);
})();
